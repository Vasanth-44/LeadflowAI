import os
from pathlib import Path

# Force tests onto the isolated leadflow_test database BEFORE importing app.*
os.environ["DB_NAME"] = "leadflow_test"

from collections.abc import Generator  # noqa: E402

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import URL, create_engine, text  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.rate_limit import auth_rate_limiter, intake_rate_limiter  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

assert settings.db_name == "leadflow_test", (
    f"Safety guard triggered: tests must run on leadflow_test, got {settings.db_name!r}"
)

BACKEND_DIR = Path(__file__).resolve().parent.parent


class CsrfTestClient(TestClient):
    """TestClient subclass that forwards leadflow_csrf cookie as X-CSRF-Token on mutations."""

    def request(self, method: str, url: str, **kwargs):  # type: ignore[override]
        headers = dict(kwargs.pop("headers", {}) or {})
        if method.upper() in {"POST", "PUT", "PATCH", "DELETE"}:
            csrf = self.cookies.get("leadflow_csrf")
            if csrf and not any(k.lower() == "x-csrf-token" for k in headers):
                headers["X-CSRF-Token"] = csrf
        return super().request(method, url, headers=headers, **kwargs)


def register_and_authenticate(
    test_client: TestClient,
    *,
    full_name: str = "Workspace Owner",
    email: str = "owner@testagency.local",
    password: str = "StrongPass#2026",
    agency_name: str = "Test Agency",
) -> dict:
    """Register a fresh workspace owner via real HTTP cookie auth and return auth user JSON."""
    resp = test_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "password": password,
            "agency_name": agency_name,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _ensure_test_database_exists() -> None:
    """Create the isolated leadflow_test database if it does not already exist."""
    admin_url = URL.create(
        drivername="postgresql+pg8000",
        username=settings.db_user,
        password=settings.db_password.get_secret_value(),
        host=settings.db_host,
        port=settings.db_port,
        database="postgres",
    )
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :db_name"),
                {"db_name": settings.db_name},
            ).scalar_one_or_none()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{settings.db_name}"'))
    finally:
        admin_engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def apply_test_migrations() -> Generator[None, None, None]:
    """Reset isolated leadflow_test to empty and run Alembic migrations from scratch."""
    _ensure_test_database_exists()
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")
    yield


def _reset_test_state() -> None:
    intake_rate_limiter.reset()
    auth_rate_limiter.reset()
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE password_reset_tokens, user_sessions, users, "
                "leads RESTART IDENTITY CASCADE"
            )
        )
        conn.execute(text("DELETE FROM agencies WHERE id > 1"))
        conn.execute(
            text(
                "SELECT setval(pg_get_serial_sequence('agencies', 'id'), "
                "COALESCE((SELECT MAX(id) FROM agencies), 1))"
            )
        )


@pytest.fixture(autouse=True)
def clean_leads_table() -> Generator[None, None, None]:
    """Keep the isolated test tables clean for every test."""
    _reset_test_state()
    yield
    _reset_test_state()


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Yield an unauthenticated FastAPI TestClient backed by leadflow_test."""
    with CsrfTestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_client() -> Generator[TestClient, None, None]:
    """Yield an authenticated OWNER TestClient backed by leadflow_test."""
    with CsrfTestClient(app) as test_client:
        register_and_authenticate(test_client)
        yield test_client


@pytest.fixture()
def db_session() -> Generator:
    """Yield an isolated SQLAlchemy session bound to leadflow_test."""
    with SessionLocal() as db:
        yield db
