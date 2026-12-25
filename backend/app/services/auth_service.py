import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.config import get_settings
from app.database import DBConnection, get_db
from app.models import User, UserProfile, new_uuid, utcnow_iso
from app.schemas import EvalTokenRequest, LoginRequest, ProfileUpdateRequest, SignupRequest
from app.services.email_service import send_password_reset_email
from app.services.eta import get_city_defaults
from app.services.guardrails import normalize_allergen_list

try:
    import bcrypt  # type: ignore
except ImportError:
    bcrypt = None

try:
    import jwt as pyjwt  # type: ignore
except ImportError:
    pyjwt = None


bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    if bcrypt is not None:
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    if password_hash.startswith("pbkdf2_sha256$"):
        try:
            _, salt, expected_hex = password_hash.split("$", 2)
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
            return hmac.compare_digest(dk.hex(), expected_hex)
        except ValueError:
            return False
    if bcrypt is not None:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    return False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(user_id: str, email: str, is_eval: bool = False, token_version: int = 0) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user_id,
        "email": email,
        "is_eval": is_eval,
        "ver": int(token_version),
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    if pyjwt is not None:
        return pyjwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

    header = {"alg": "HS256", "typ": "JWT"}
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(settings.JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    if not token or not token.strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token.")
    if pyjwt is not None:
        try:
            return pyjwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid or expired token: {exc}",
            )

    parts = token.split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed bearer token.")
    h_b64, p_b64, s_b64 = parts
    try:
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = hmac.new(settings.JWT_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(s_b64)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token signature.")
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token payload.")

    if int(payload.get("exp", 0)) < int(datetime.now(timezone.utc).timestamp()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired.")
    return payload


def load_user_by_id(conn: DBConnection, user_id: str) -> User | None:
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return None
    prof_row = conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,)).fetchone()
    pref_row = conn.execute("SELECT * FROM user_preferences WHERE user_id = ?", (user_id,)).fetchone()
    if not prof_row:
        return None
    profile = UserProfile(
        id=prof_row["id"],
        user_id=prof_row["user_id"],
        diet=prof_row["diet"],
        allergens=json.loads(prof_row["allergens"] or "[]"),
        city=prof_row["city"],
        delivery_address=prof_row["delivery_address"],
        lat=float(prof_row["lat"]),
        lng=float(prof_row["lng"]),
        default_budget=float(prof_row["default_budget"]) if prof_row["default_budget"] is not None else None,
        max_spice_level=int(pref_row["max_spice_level"]) if pref_row else 5,
        preferred_cuisines=json.loads(pref_row["preferred_cuisines"] or "[]") if pref_row else [],
        ordering_mode=(prof_row["ordering_mode"] if "ordering_mode" in prof_row.keys() and prof_row["ordering_mode"] else "individual"),
    )
    return User(
        id=row["id"],
        email=row["email"],
        name=row["name"],
        is_eval=bool(row["is_eval"]),
        profile=profile,
    )


def get_user_from_bearer_token(conn: DBConnection, token: str) -> User:
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject.")
    row = conn.execute("SELECT token_version FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    db_ver = int(row["token_version"] or 0)
    if int(payload.get("ver", 0)) != db_ver:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired due to password reset. Please sign in again.",
        )
    user = load_user_by_id(conn, user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found.")
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    conn: DBConnection = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization: Bearer <token> header is required.",
        )
    return get_user_from_bearer_token(conn, credentials.credentials)


def _create_user_records(
    conn: DBConnection,
    *,
    email: str,
    name: str,
    password_hash: str,
    is_eval: bool,
    diet: str,
    allergens: list[str],
    city: str,
    delivery_address: str | None,
    default_budget: float | None,
    ordering_mode: str = "individual",
) -> User:
    now = utcnow_iso()
    user_id = new_uuid()
    profile_id = new_uuid()
    pref_id = new_uuid()
    cart_id = new_uuid()

    canonical_city, lat, lng, default_addr = get_city_defaults(city)
    addr = delivery_address.strip() if delivery_address and delivery_address.strip() else default_addr
    norm_allergens = sorted(normalize_allergen_list(allergens))

    conn.execute(
        "INSERT INTO users (id, email, name, password_hash, is_eval, token_version, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
        (user_id, email.lower(), name, password_hash, 1 if is_eval else 0, now),
    )
    conn.execute(
        """
        INSERT INTO user_profiles (id, user_id, diet, ordering_mode, allergens, city, delivery_address, lat, lng, default_budget, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (profile_id, user_id, diet, ordering_mode or "individual", json.dumps(norm_allergens), canonical_city, addr, lat, lng, default_budget, now),
    )
    conn.execute(
        """
        INSERT INTO user_preferences (id, user_id, max_spice_level, preferred_cuisines, notes, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (pref_id, user_id, 5, "[]", "", now),
    )
    conn.execute(
        "INSERT INTO carts (id, user_id, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (cart_id, user_id, now, now),
    )
    conn.commit()
    user = load_user_by_id(conn, user_id)
    assert user is not None
    return user


def signup_user(conn: DBConnection, req: SignupRequest) -> tuple[User, str]:
    existing = conn.execute("SELECT id FROM users WHERE email = ?", (req.email.lower(),)).fetchone()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")
    user = _create_user_records(
        conn,
        email=req.email,
        name=req.name,
        password_hash=hash_password(req.password),
        is_eval=False,
        diet=req.diet,
        allergens=req.allergens,
        city=req.city,
        delivery_address=req.delivery_address,
        default_budget=req.default_budget,
        ordering_mode=req.ordering_mode or "individual",
    )
    token = create_access_token(user.id, user.email, is_eval=False)
    return user, token


def login_user(conn: DBConnection, req: LoginRequest) -> tuple[User, str]:
    row = conn.execute("SELECT * FROM users WHERE email = ?", (req.email.lower(),)).fetchone()
    if not row or not verify_password(req.password, row["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    user = load_user_by_id(conn, row["id"])
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User profile missing.")
    token = create_access_token(
        user.id,
        user.email,
        is_eval=user.is_eval,
        token_version=int(row["token_version"] or 0),
    )
    return user, token


def create_eval_user_and_token(conn: DBConnection, req: EvalTokenRequest) -> tuple[User, str]:
    eval_tag = secrets.token_hex(8)
    user = _create_user_records(
        conn,
        email=f"eval-{eval_tag}@eval.twiggygenie.local",
        name=f"Eval User {eval_tag[:6]}",
        password_hash=hash_password(secrets.token_urlsafe(24)),
        is_eval=True,
        diet=req.diet,
        allergens=req.allergens,
        city=req.city,
        delivery_address=req.delivery_address,
        default_budget=req.budget,
    )
    token = create_access_token(user.id, user.email, is_eval=True)
    return user, token


def update_user_profile(conn: DBConnection, user: User, req: ProfileUpdateRequest) -> User:
    now = utcnow_iso()
    if req.name is not None:
        conn.execute("UPDATE users SET name = ? WHERE id = ?", (req.name.strip(), user.id))

    city = user.profile.city
    lat = user.profile.lat
    lng = user.profile.lng
    delivery_address = user.profile.delivery_address

    if req.city is not None and req.city.strip():
        canonical_city, def_lat, def_lng, def_addr = get_city_defaults(req.city)
        city = canonical_city
        if req.lat is None:
            lat = def_lat
        if req.lng is None:
            lng = def_lng
        if req.delivery_address is None:
            delivery_address = def_addr

    if req.lat is not None:
        lat = req.lat
    if req.lng is not None:
        lng = req.lng
    if req.delivery_address is not None:
        delivery_address = req.delivery_address.strip()

    diet = req.diet if req.diet is not None else user.profile.diet
    ordering_mode = req.ordering_mode if req.ordering_mode is not None else getattr(user.profile, "ordering_mode", "individual")
    allergens = (
        sorted(normalize_allergen_list(req.allergens))
        if req.allergens is not None
        else user.profile.allergens
    )
    default_budget = req.default_budget if req.default_budget is not None else user.profile.default_budget

    conn.execute(
        """
        UPDATE user_profiles
        SET diet = ?, ordering_mode = ?, allergens = ?, city = ?, delivery_address = ?, lat = ?, lng = ?, default_budget = ?, updated_at = ?
        WHERE user_id = ?
        """,
        (diet, ordering_mode, json.dumps(allergens), city, delivery_address, lat, lng, default_budget, now, user.id),
    )

    max_spice = req.max_spice_level if req.max_spice_level is not None else user.profile.max_spice_level
    pref_cuisines = (
        req.preferred_cuisines if req.preferred_cuisines is not None else user.profile.preferred_cuisines
    )
    conn.execute(
        """
        UPDATE user_preferences
        SET max_spice_level = ?, preferred_cuisines = ?, updated_at = ?
        WHERE user_id = ?
        """,
        (max_spice, json.dumps(pref_cuisines), now, user.id),
    )
    conn.commit()
    updated = load_user_by_id(conn, user.id)
    assert updated is not None
    return updated


# --- Password Reset & Rate Limiting ---

GENERIC_RESET_MESSAGE = (
    "If an account exists with this email, you will receive password reset instructions."
)

_reset_rl_lock = threading.Lock()
_reset_rl_buckets: dict[str, list[float]] = {}


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _check_reset_rate_limit(key: str) -> None:
    settings = get_settings()
    now = time.time()
    window = settings.PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS
    max_req = settings.PASSWORD_RESET_RATE_LIMIT_MAX
    with _reset_rl_lock:
        timestamps = [t for t in _reset_rl_buckets.get(key, []) if now - t < window]
        if len(timestamps) >= max_req:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many password reset requests. Please try again later.",
            )
        timestamps.append(now)
        _reset_rl_buckets[key] = timestamps


def clear_reset_rate_limits() -> None:
    with _reset_rl_lock:
        _reset_rl_buckets.clear()


def request_password_reset(conn: DBConnection, email: str, client_ip: str = "unknown") -> str:
    """
    Create a single-use, hashed, expiring password reset token and email it if the account exists.
    Always returns the same generic message to prevent email enumeration.
    """
    normalized_email = email.strip().lower()
    _check_reset_rate_limit(f"ip:{client_ip}")
    _check_reset_rate_limit(f"email:{normalized_email}")

    user_row = conn.execute("SELECT id, email FROM users WHERE email = ?", (normalized_email,)).fetchone()
    if not user_row:
        return GENERIC_RESET_MESSAGE

    settings = get_settings()
    now_dt = datetime.now(timezone.utc)
    expires_dt = now_dt + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_reset_token(raw_token)

    # Invalidate any prior unused reset tokens for this user
    conn.execute(
        "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
        (now_dt.isoformat(), user_row["id"]),
    )
    conn.execute(
        """
        INSERT INTO password_reset_tokens (id, user_id, token_hash, expires_at, used_at, created_at)
        VALUES (?, ?, ?, ?, NULL, ?)
        """,
        (new_uuid(), user_row["id"], token_hash, expires_dt.isoformat(), now_dt.isoformat()),
    )
    conn.commit()

    reset_link = f"{settings.FRONTEND_BASE_URL}/?reset_token={raw_token}"
    send_password_reset_email(
        to_email=user_row["email"],
        reset_link=reset_link,
        expires_minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES,
    )
    return GENERIC_RESET_MESSAGE


def _get_valid_reset_token_row(conn: DBConnection, raw_token: str):
    if not raw_token or not raw_token.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link is invalid.",
        )
    token_hash = _hash_reset_token(raw_token.strip())
    row = conn.execute(
        "SELECT * FROM password_reset_tokens WHERE token_hash = ?",
        (token_hash,),
    ).fetchone()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link is invalid.",
        )
    if row["used_at"] is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link has already been used.",
        )
    expires_at = datetime.fromisoformat(row["expires_at"])
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link has expired. Please request a new one.",
        )
    return row


def validate_reset_token(conn: DBConnection, raw_token: str) -> None:
    _get_valid_reset_token_row(conn, raw_token)


def reset_password_with_token(
    conn: DBConnection,
    raw_token: str,
    new_password: str,
    confirm_password: str,
) -> str:
    if new_password != confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password and confirm password do not match.",
        )
    if len(new_password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters long.",
        )

    row = _get_valid_reset_token_row(conn, raw_token)
    now_iso = utcnow_iso()
    new_hash = hash_password(new_password)

    # Atomic single-use consumption
    cursor = conn.execute(
        "UPDATE password_reset_tokens SET used_at = ? WHERE id = ? AND used_at IS NULL",
        (now_iso, row["id"]),
    )
    if cursor.rowcount != 1:
        conn.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This password reset link has already been used.",
        )

    # Invalidate any other open reset tokens and revoke all existing JWT sessions via token_version++
    conn.execute(
        "UPDATE password_reset_tokens SET used_at = ? WHERE user_id = ? AND used_at IS NULL",
        (now_iso, row["user_id"]),
    )
    conn.execute(
        "UPDATE users SET password_hash = ?, token_version = COALESCE(token_version, 0) + 1 WHERE id = ?",
        (new_hash, row["user_id"]),
    )
    conn.commit()
    return "Your password has been reset successfully. Please sign in with your new password."
