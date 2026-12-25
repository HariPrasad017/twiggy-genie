import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse
import pytest
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

EXPECTED_TEST_DB_NAME = "twiggy_genie_test"

# Enforce PostgreSQL-only isolated test database via TEST_DATABASE_URL
_test_db_url = (os.environ.get("TEST_DATABASE_URL") or "").strip()
if not _test_db_url or not _test_db_url.startswith(("postgres://", "postgresql://", "postgresql+psycopg2://")):
    raise RuntimeError(
        "PostgreSQL-only mode: set TEST_DATABASE_URL to a valid PostgreSQL URL "
        f"pointing to '{EXPECTED_TEST_DB_NAME}' before running pytest."
    )

_parsed_url_db = urlparse(_test_db_url).path.lstrip("/")
if _parsed_url_db != EXPECTED_TEST_DB_NAME:
    raise RuntimeError(
        f"SAFETY ABORT: TEST_DATABASE_URL must target '{EXPECTED_TEST_DB_NAME}', "
        f"got '{_parsed_url_db}'. Refusing to run tests against a non-test database."
    )

# Override DATABASE_URL for the pytest process so app, fixtures, and Alembic all use TEST_DATABASE_URL
os.environ["DATABASE_URL"] = _test_db_url
os.environ.setdefault("ORDER_STATUS_DELAY_SECONDS", "1.0")
os.environ.setdefault("LLM_PROVIDER", "fallback")


def assert_connected_to_test_db() -> str:
    """Explicit runtime assertion verifying the active PostgreSQL connection is twiggy_genie_test."""
    from app.database import db_session

    with db_session(_test_db_url) as conn:
        row = conn.execute("SELECT current_database() AS db").fetchone()
        actual_db = str(row["db"]) if row else ""
    if actual_db != EXPECTED_TEST_DB_NAME:
        raise RuntimeError(
            f"SAFETY ABORT: connected database is '{actual_db}', expected '{EXPECTED_TEST_DB_NAME}'."
        )
    return actual_db


@pytest.fixture(scope="session", autouse=True)
def _verify_and_migrate_test_db():
    assert_connected_to_test_db()
    env = dict(os.environ)
    env["DATABASE_URL"] = _test_db_url
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_DIR),
        env=env,
        check=True,
    )
    assert_connected_to_test_db()


@pytest.fixture(scope="session")
def server_url():
    from app.config import get_settings
    get_settings.cache_clear()

    from app.main import create_app
    app = create_app()

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    for _ in range(50):
        if server.started:
            break
        time.sleep(0.1)

    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)
