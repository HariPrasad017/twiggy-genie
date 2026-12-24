from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import uuid
import requests
from app.database import db_session
from app.services.auth_service import clear_reset_rate_limits
from app.services.email_service import DEV_OUTBOX_DIR


def _signup_user(server_url: str, password: str = "OldPass123!") -> tuple[str, str]:
    email = f"pwreset_{uuid.uuid4().hex[:8]}@example.com"
    resp = requests.post(
        f"{server_url}/api/auth/signup",
        json={
            "email": email,
            "name": "Reset Tester",
            "password": password,
            "diet": "jain",
            "allergens": ["peanut"],
            "city": "Mumbai",
            "default_budget": 600,
        },
        timeout=5,
    )
    assert resp.status_code == 200
    return email, resp.json()["access_token"]


def _read_last_reset_token() -> str:
    outbox_file = DEV_OUTBOX_DIR / "last_reset_email.json"
    assert outbox_file.exists(), "Expected dev reset email outbox file to exist"
    data = json.loads(outbox_file.read_text(encoding="utf-8"))
    link = data["reset_link"]
    qs = parse_qs(urlparse(link).query)
    assert "reset_token" in qs
    return qs["reset_token"][0]


def test_password_reset_full_lifecycle_and_jwt_revocation(server_url):
    clear_reset_rate_limits()
    email, old_jwt = _signup_user(server_url, "OldPass123!")

    # 1. Existing user can access profile with initial JWT
    prof_before = requests.get(
        f"{server_url}/api/profile",
        headers={"Authorization": f"Bearer {old_jwt}"},
        timeout=5,
    )
    assert prof_before.status_code == 200
    assert prof_before.json()["diet"] == "jain"

    # 2. Request password reset (generic response; no token leaked in API response)
    fp = requests.post(
        f"{server_url}/api/auth/forgot-password",
        json={"email": email},
        timeout=5,
    )
    assert fp.status_code == 200
    generic_msg = fp.json()["message"]
    assert "If an account exists" in generic_msg
    assert "reset_token" not in fp.text

    # 3. Non-existent email returns exact same generic message (no email enumeration)
    fp_missing = requests.post(
        f"{server_url}/api/auth/forgot-password",
        json={"email": f"nobody_{uuid.uuid4().hex[:8]}@example.com"},
        timeout=5,
    )
    assert fp_missing.status_code == 200
    assert fp_missing.json()["message"] == generic_msg

    # 4. Reset token retrieved from dev outbox is valid and stored HASHED (never plaintext)
    raw_token = _read_last_reset_token()
    with db_session() as conn:
        plaintext_hit = conn.execute(
            "SELECT id FROM password_reset_tokens WHERE token_hash = ?",
            (raw_token,),
        ).fetchone()
        assert plaintext_hit is None

    val_ok = requests.post(
        f"{server_url}/api/auth/reset-password/validate",
        json={"token": raw_token},
        timeout=5,
    )
    assert val_ok.status_code == 200
    assert val_ok.json()["valid"] is True

    # 5. Password mismatch rejected
    mismatch = requests.post(
        f"{server_url}/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewPassword456!",
            "confirm_password": "DifferentPassword!",
        },
        timeout=5,
    )
    assert mismatch.status_code == 400

    # 6. Complete password reset with valid token
    reset_ok = requests.post(
        f"{server_url}/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewPassword456!",
            "confirm_password": "NewPassword456!",
        },
        timeout=5,
    )
    assert reset_ok.status_code == 200

    # 7. Old JWT session is now revoked (token_version incremented)
    old_jwt_check = requests.get(
        f"{server_url}/api/profile",
        headers={"Authorization": f"Bearer {old_jwt}"},
        timeout=5,
    )
    assert old_jwt_check.status_code == 401

    # 8. Reused token is rejected
    reuse = requests.post(
        f"{server_url}/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "AnotherPassword789!",
            "confirm_password": "AnotherPassword789!",
        },
        timeout=5,
    )
    assert reuse.status_code == 400

    # 9. Old password no longer works; new password works and profile data intact
    old_login = requests.post(
        f"{server_url}/api/auth/login",
        json={"email": email, "password": "OldPass123!"},
        timeout=5,
    )
    assert old_login.status_code == 401

    new_login = requests.post(
        f"{server_url}/api/auth/login",
        json={"email": email, "password": "NewPassword456!"},
        timeout=5,
    )
    assert new_login.status_code == 200
    new_jwt = new_login.json()["access_token"]
    prof_after = requests.get(
        f"{server_url}/api/profile",
        headers={"Authorization": f"Bearer {new_jwt}"},
        timeout=5,
    ).json()
    assert prof_after["diet"] == "jain"
    assert prof_after["allergens"] == ["peanut"]
    assert prof_after["city"] == "Mumbai"
    assert prof_after["default_budget"] == 600


def test_expired_and_invalid_reset_tokens_rejected(server_url):
    clear_reset_rate_limits()
    # Short invalid token must return clean 400 (not 422 "String should have at least 16 characters")
    short_inv = requests.post(
        f"{server_url}/api/auth/reset-password/validate",
        json={"token": "short"},
        timeout=5,
    )
    assert short_inv.status_code == 400
    assert "invalid" in short_inv.json()["detail"].lower()

    # Invalid token
    inv = requests.post(
        f"{server_url}/api/auth/reset-password/validate",
        json={"token": "not-a-real-reset-token-123456"},
        timeout=5,
    )
    assert inv.status_code == 400

    # Expired token
    email, _ = _signup_user(server_url)
    requests.post(f"{server_url}/api/auth/forgot-password", json={"email": email}, timeout=5)
    raw_token = _read_last_reset_token()
    past_iso = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    with db_session() as conn:
        conn.execute("UPDATE password_reset_tokens SET expires_at = ?", (past_iso,))
        conn.commit()

    exp = requests.post(
        f"{server_url}/api/auth/reset-password",
        json={
            "token": raw_token,
            "new_password": "NewPassword456!",
            "confirm_password": "NewPassword456!",
        },
        timeout=5,
    )
    assert exp.status_code == 400
    assert "expired" in exp.json()["detail"].lower()


def test_password_reset_rate_limiting(server_url):
    clear_reset_rate_limits()
    email = f"rl_{uuid.uuid4().hex[:8]}@example.com"
    statuses = [
        requests.post(f"{server_url}/api/auth/forgot-password", json={"email": email}, timeout=5).status_code
        for _ in range(7)
    ]
    assert 200 in statuses
    assert 429 in statuses


def test_reset_password_succeeds_after_init_db_upgrades_legacy_users_table(tmp_path):
    """Reproduces missing users.token_version on a pre-0002 SQLite DB and verifies init_db() adds it."""
    import sqlite3
    from app.database import db_session, init_db
    from app.schemas import LoginRequest, SignupRequest
    from app.services.auth_service import (
        get_user_from_bearer_token,
        login_user,
        request_password_reset,
        reset_password_with_token,
        signup_user,
        validate_reset_token,
    )

    legacy_db = tmp_path / "legacy.db"
    raw = sqlite3.connect(legacy_db)
    raw.execute(
        """
        CREATE TABLE users (
            id VARCHAR(64) PRIMARY KEY,
            email VARCHAR(255) NOT NULL UNIQUE,
            name VARCHAR(120) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            is_eval INTEGER NOT NULL DEFAULT 0,
            created_at VARCHAR(64) NOT NULL
        )
        """
    )
    raw.commit()
    raw.close()

    db_url = f"sqlite:///{legacy_db.as_posix()}"
    init_db(db_url)
    clear_reset_rate_limits()

    with db_session(db_url) as conn:
        user, old_jwt = signup_user(
            conn,
            SignupRequest(email="legacy@example.com", name="Legacy User", password="OldPass123"),
        )
        request_password_reset(conn, "legacy@example.com", client_ip="127.0.0.1")
        raw_token = _read_last_reset_token()
        validate_reset_token(conn, raw_token)
        msg = reset_password_with_token(conn, raw_token, "NewPass123", "NewPass123")
        assert "reset successfully" in msg.lower()

        row = conn.execute("SELECT token_version FROM users WHERE id = ?", (user.id,)).fetchone()
        assert int(row["token_version"]) == 1

        # Old JWT is revoked
        try:
            get_user_from_bearer_token(conn, old_jwt)
            assert False, "Expected old JWT to be rejected after password reset"
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 401

        # New password works
        _, new_jwt = login_user(conn, LoginRequest(email="legacy@example.com", password="NewPass123"))
        assert get_user_from_bearer_token(conn, new_jwt).id == user.id
