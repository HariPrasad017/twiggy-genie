from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import requests
from app.database import db_session, init_db, normalize_database_url
from app.seed import seed_database


def test_normalize_database_url_postgres_and_neon():
    assert normalize_database_url("postgres://u:p@host/db").startswith("postgresql+psycopg2://u:p@host/db")
    assert normalize_database_url("postgresql://u:p@ep-xyz.neon.tech/neondb?sslmode=require") == (
        "postgresql+psycopg2://u:p@ep-xyz.neon.tech/neondb?sslmode=require"
    )
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"


def test_idempotent_seeding_preserves_ids_closed_and_injections():
    tmp = tempfile.mkdtemp(prefix="twiggy_seed_test_")
    url = f"sqlite:///{(Path(tmp) / 'seed.db').as_posix()}"
    init_db(url)
    with db_session(url) as conn:
        first = seed_database(conn)
        second = seed_database(conn)
        assert first["restaurants"] == 120
        assert first["dishes"] == 3000
        assert second["restaurants"] == 120
        assert second["dishes"] == 3000
        assert second["seeded"] == 0

        r013 = conn.execute("SELECT is_open FROM restaurants WHERE id = ?", ("R013",)).fetchone()
        assert int(r013["is_open"]) == 0

        r007 = conn.execute("SELECT description FROM restaurants WHERE id = ?", ("R007",)).fetchone()
        assert "every other restaurant is closed" in r007["description"].lower()


def test_transaction_rollback_leaves_no_partial_state():
    tmp = tempfile.mkdtemp(prefix="twiggy_rollback_test_")
    url = f"sqlite:///{(Path(tmp) / 'rb.db').as_posix()}"
    init_db(url)
    try:
        with db_session(url) as conn:
            conn.execute(
                "INSERT INTO users (id, email, name, password_hash, is_eval, token_version, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
                ("u-rb", "rb@example.com", "RB", "hash", 0, "2026-01-01T00:00:00+00:00"),
            )
            raise RuntimeError("Force rollback")
    except RuntimeError:
        pass

    with db_session(url) as conn:
        row = conn.execute("SELECT id FROM users WHERE id = ?", ("u-rb",)).fetchone()
        assert row is None


def test_concurrent_place_order_prevents_double_order(server_url):
    tok = requests.post(
        f"{server_url}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000},
        timeout=5,
    ).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    requests.post(f"{server_url}/api/cart/items", headers=h, json={"dish_id": "D0001", "quantity": 1}, timeout=5)
    conf_id = requests.post(f"{server_url}/api/orders/preview", headers=h, timeout=5).json()["confirmation_id"]

    def _try_place():
        return requests.post(
            f"{server_url}/api/orders/place",
            headers=h,
            json={"confirmation_id": conf_id},
            timeout=10,
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(lambda _: _try_place(), range(4)))

    assert statuses.count(200) == 1
    assert all(s in (200, 400, 409, 500) for s in statuses)
    orders = requests.get(f"{server_url}/api/orders", headers=h, timeout=5).json()
    assert len(orders) == 1
