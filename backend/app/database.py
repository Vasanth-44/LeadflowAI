import logging
import os
import ssl
from collections.abc import Generator
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger("leadflow.database")

# Ensure backend/.env is also loaded for tools/subprocesses reading os.environ
load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")

# Construct database URL safely without string interpolation
DATABASE_URL = URL.create(
    drivername="postgresql+pg8000",
    username=settings.db_user,
    password=settings.db_password.get_secret_value(),
    host=settings.db_host,
    port=settings.db_port,
    database=settings.db_name,
)

_LOCAL_DB_HOSTS = {"127.0.0.1", "localhost", "::1", "postgres"}


def _parse_optional_bool(raw: str | None) -> bool | None:
    if raw is None or not raw.strip():
        return None
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on", "require"}:
        return True
    if normalized in {"0", "false", "no", "off", "disable"}:
        return False
    raise RuntimeError(f"Invalid DB_SSL boolean value: {raw!r}")


def build_connect_args(db_host: str, *, db_ssl: bool | None = None) -> dict[str, Any]:
    """Build pg8000 connect_args with verified TLS for remote PostgreSQL hosts (e.g., Neon).

    Local Docker/CI PostgreSQL hosts run without TLS by default, while remote hosts
    (or explicit DB_SSL=true) require a verified ssl.create_default_context().
    """
    resolved_ssl = (
        db_ssl
        if db_ssl is not None
        else _parse_optional_bool(os.getenv("DB_SSL"))
    )
    use_ssl = (
        resolved_ssl
        if resolved_ssl is not None
        else db_host.strip().lower() not in _LOCAL_DB_HOSTS
    )
    if not use_ssl:
        return {}
    ssl_context = ssl.create_default_context()
    return {"ssl_context": ssl_context}


CONNECT_ARGS = build_connect_args(settings.db_host)

# Create SQLAlchemy engine with connection pooling, health pre-ping, and pg8000 SSL support
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    connect_args=CONNECT_ARGS,
)

# Create database session factory
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)


def verify_database_connection() -> int:
    """Verify PostgreSQL connectivity by executing SELECT 1."""
    try:
        with engine.connect() as connection:
            result = connection.execute(text("SELECT 1"))
            return int(result.scalar_one())
    except SQLAlchemyError as exc:
        logger.error("PostgreSQL connection check failed: %s", exc.__class__.__name__)
        raise RuntimeError(
            f"Unable to connect to PostgreSQL at {settings.db_host}:{settings.db_port}/{settings.db_name}. "
            "Ensure Docker PostgreSQL is running and backend/.env credentials are valid."
        ) from exc


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a database session per request."""
    db = SessionLocal()
    try:
        yield db
    except SQLAlchemyError as exc:
        logger.error("Database session error: %s", exc.__class__.__name__)
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
