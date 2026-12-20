import logging
from collections.abc import Generator
from pathlib import Path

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

# Create SQLAlchemy engine with connection pooling and health pre-ping
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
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
