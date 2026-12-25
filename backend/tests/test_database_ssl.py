import importlib.util
from pathlib import Path
import ssl

from sqlalchemy import pool

from app import database


def test_build_connect_args_enables_verified_tls_for_neon_remote_host(monkeypatch) -> None:
    monkeypatch.delenv("DB_SSL", raising=False)
    args = database.build_connect_args("ep-cool-forest-123456.us-east-2.aws.neon.tech")

    assert "ssl_context" in args
    ctx = args["ssl_context"]
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


def test_build_connect_args_preserves_local_postgres_defaults(monkeypatch) -> None:
    monkeypatch.delenv("DB_SSL", raising=False)
    for host in ("127.0.0.1", "localhost", "::1", "postgres"):
        assert database.build_connect_args(host) == {}


def test_build_connect_args_respects_explicit_db_ssl_override(monkeypatch) -> None:
    monkeypatch.setenv("DB_SSL", "true")
    forced = database.build_connect_args("127.0.0.1")
    assert isinstance(forced.get("ssl_context"), ssl.SSLContext)

    monkeypatch.setenv("DB_SSL", "false")
    disabled = database.build_connect_args("ep-demo.aws.neon.tech")
    assert disabled == {}


def test_sqlalchemy_engine_preserves_pg8000_and_pooling() -> None:
    assert database.DATABASE_URL.drivername == "postgresql+pg8000"
    assert database.engine.dialect.driver == "pg8000"
    assert database.engine.pool._pre_ping is True
    assert database.engine.pool.size() == 5
    assert database.engine.pool._max_overflow == 10
    assert database.SessionLocal.kw["bind"] is database.engine


def test_alembic_env_applies_connect_args_and_nullpool(monkeypatch) -> None:
    env_path = Path(__file__).resolve().parents[1] / "alembic" / "env.py"
    captured: dict = {}

    class DummyConn:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    class DummyEngine:
        def connect(self):
            return DummyConn()

    def fake_create_engine(url, **kwargs):
        captured["url"] = url
        captured["kwargs"] = kwargs
        return DummyEngine()

    class DummyTx:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    class DummyContext:
        config = type("Cfg", (), {"config_file_name": None})()

        @staticmethod
        def is_offline_mode() -> bool:
            return False

        @staticmethod
        def configure(**_kwargs) -> None:
            return None

        @staticmethod
        def begin_transaction():
            return DummyTx()

        @staticmethod
        def run_migrations() -> None:
            return None

    import alembic.context as alembic_ctx
    import sqlalchemy

    monkeypatch.setattr(alembic_ctx, "config", DummyContext.config, raising=False)
    monkeypatch.setattr(alembic_ctx, "is_offline_mode", DummyContext.is_offline_mode)
    monkeypatch.setattr(alembic_ctx, "configure", DummyContext.configure)
    monkeypatch.setattr(alembic_ctx, "begin_transaction", DummyContext.begin_transaction)
    monkeypatch.setattr(alembic_ctx, "run_migrations", DummyContext.run_migrations)
    monkeypatch.setattr(sqlalchemy, "create_engine", fake_create_engine)

    spec = importlib.util.spec_from_file_location("alembic_env_test_mod", env_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    assert captured["url"] == database.DATABASE_URL
    assert captured["kwargs"]["poolclass"] is pool.NullPool
    assert captured["kwargs"]["connect_args"] == database.CONNECT_ARGS
