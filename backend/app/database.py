from contextlib import contextmanager
import logging
from pathlib import Path
import time
from typing import Any, Generator
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from app.config import get_settings
from app.db_models import Base

logger = logging.getLogger(__name__)


def normalize_database_url(database_url: str) -> str:
    """
    Normalize PostgreSQL URLs (e.g. Neon/Render/Heroku 'postgres://')
    to SQLAlchemy 2.0 compatible 'postgresql+psycopg2://'.
    Preserves SQLite URLs unchanged.
    """
    url = (database_url or "").strip()
    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://"):]
    elif url.startswith("postgresql://") and "+psycopg2" not in url and "+psycopg" not in url:
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    if url.startswith("sqlite:///"):
        path_str = url[len("sqlite:///"):]
        if path_str and path_str != ":memory:":
            Path(path_str).parent.mkdir(parents=True, exist_ok=True)
    return url


def is_postgres_url(database_url: str | None = None) -> bool:
    url = normalize_database_url(database_url or get_settings().DATABASE_URL)
    return url.startswith("postgresql")


def _build_engine(database_url: str) -> Engine:
    url = normalize_database_url(database_url)
    if url.startswith("sqlite"):
        eng = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 30.0},
            pool_pre_ping=True,
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_conn, _connection_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return eng

    # PostgreSQL (supports Neon SSL via sslmode=require in URL or connect_args)
    connect_args: dict[str, Any] = {}
    if "neon.tech" in url and "sslmode=" not in url:
        connect_args["sslmode"] = "require"

    return create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_recycle=300,
    )


_engines: dict[str, Engine] = {}
_sessionmakers: dict[str, sessionmaker] = {}


def get_engine(database_url: str | None = None) -> Engine:
    url = normalize_database_url(database_url or get_settings().DATABASE_URL)
    if url not in _engines:
        _engines[url] = _build_engine(url)
        _sessionmakers[url] = sessionmaker(autocommit=False, autoflush=False, bind=_engines[url])
    return _engines[url]


def get_sessionmaker(database_url: str | None = None) -> sessionmaker:
    url = normalize_database_url(database_url or get_settings().DATABASE_URL)
    if url not in _sessionmakers:
        get_engine(url)
    return _sessionmakers[url]


def wait_for_db(database_url: str | None = None, max_attempts: int = 10, delay_seconds: float = 1.5) -> None:
    """Wait until the configured database accepts connections (useful in Docker/PostgreSQL startup)."""
    engine = get_engine(database_url)
    last_err: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as exc:
            last_err = exc
            logger.warning("Database readiness check %d/%d failed: %s", attempt, max_attempts, exc)
            if attempt < max_attempts:
                time.sleep(delay_seconds)
    raise RuntimeError(f"Database failed to become ready after {max_attempts} attempts: {last_err}")


def _ensure_schema_columns(engine: Engine) -> None:
    """Ensure additive columns exist on pre-existing tables created before Alembic 0002."""
    insp = inspect(engine)
    if "users" in insp.get_table_names():
        user_cols = {col["name"] for col in insp.get_columns("users")}
        if "token_version" not in user_cols:
            with engine.begin() as conn:
                conn.execute(
                    text("ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0")
                )


def init_db(database_url: str | None = None) -> None:
    """Ensure schema exists via SQLAlchemy metadata (Alembic is used in production migrations)."""
    engine = get_engine(database_url)
    Base.metadata.create_all(bind=engine)
    _ensure_schema_columns(engine)


class DBConnection:
    """
    Thin SQLAlchemy Session wrapper providing familiar .execute(sql, params)
    using dialect-agnostic named or positional bindings across PostgreSQL and SQLite.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    @property
    def dialect_name(self) -> str:
        bind = self._session.get_bind()
        return bind.dialect.name if bind is not None else "unknown"

    def execute(self, sql: Any, params: dict[str, Any] | tuple[Any, ...] | list[Any] | None = None):
        if isinstance(sql, str):
            if isinstance(params, (tuple, list)):
                # Convert legacy '?' positional placeholders to named ':p0', ':p1', ...
                named_params: dict[str, Any] = {}
                idx = 0

                def _replace_q():
                    nonlocal idx
                    parts = sql.split("?")
                    out = parts[0]
                    for part in parts[1:]:
                        key = f"p{idx}"
                        named_params[key] = params[idx]
                        idx += 1
                        out += f":{key}{part}"
                    return out

                return self._session.execute(text(_replace_q()), named_params)
            if isinstance(params, dict):
                return self._session.execute(text(sql), params)
            return self._session.execute(text(sql))
        if isinstance(params, dict):
            return self._session.execute(sql, params)
        return self._session.execute(sql)

    def commit(self) -> None:
        self._session.commit()

    def rollback(self) -> None:
        self._session.rollback()

    def close(self) -> None:
        self._session.close()


class _RowResultProxy:
    """Adapter exposing RowMapping (dict-like + indexable) for both PostgreSQL and SQLite."""

    def __init__(self, sa_result) -> None:
        self._sa_result = sa_result

    @property
    def rowcount(self) -> int:
        return int(self._sa_result.rowcount or 0)

    def _wrap(self, row):
        if row is None:
            return None
        return _DualRow(row)

    def fetchone(self):
        return self._wrap(self._sa_result.fetchone())

    def fetchall(self):
        return [self._wrap(r) for r in self._sa_result.fetchall()]


class _DualRow:
    """Supports both row['col'] and row[0] and dict(row) on SQLAlchemy rows."""

    def __init__(self, row) -> None:
        self._row = row
        self._mapping = row._mapping

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._row[key]
        return self._mapping[key]

    def get(self, key: str, default=None):
        return self._mapping.get(key, default)

    def keys(self):
        return self._mapping.keys()

    def __iter__(self):
        return iter(self._mapping.keys())

    def items(self):
        return self._mapping.items()

    def __repr__(self) -> str:
        return repr(dict(self._mapping))


# Patch DBConnection.execute to return _RowResultProxy
_orig_execute = DBConnection.execute


def _proxied_execute(self: DBConnection, sql: Any, params: dict[str, Any] | tuple[Any, ...] | list[Any] | None = None):
    return _RowResultProxy(_orig_execute(self, sql, params))


DBConnection.execute = _proxied_execute  # type: ignore[method-assign]


def get_db() -> Generator[DBConnection, Any, None]:
    SessionLocal = get_sessionmaker()
    session = SessionLocal()
    conn = DBConnection(session)
    try:
        yield conn
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def db_session(database_url: str | None = None) -> Generator[DBConnection, Any, None]:
    SessionLocal = get_sessionmaker(database_url)
    session = SessionLocal()
    conn = DBConnection(session)
    try:
        yield conn
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
