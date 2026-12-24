import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path
import pytest
import uvicorn

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Use explicit DATABASE_URL if provided (e.g. PostgreSQL); otherwise default to isolated SQLite
if not os.environ.get("DATABASE_URL"):
    _TMP_DIR = tempfile.mkdtemp(prefix="twiggy_test_")
    _DB_PATH = Path(_TMP_DIR) / "test_twiggy.db"
    os.environ["DATABASE_URL"] = f"sqlite:///{_DB_PATH.as_posix()}"
os.environ.setdefault("ORDER_STATUS_DELAY_SECONDS", "1.0")
os.environ.setdefault("LLM_PROVIDER", "fallback")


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
