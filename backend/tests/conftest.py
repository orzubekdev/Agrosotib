"""Shared pytest fixtures for the database test suite.

Requires a running Postgres + PostGIS instance reachable at TEST_DATABASE_URL
(defaults to the `agrosotib_test` database next to the dev one — see
backend/.env.example). Start it with:

    cd infra && docker compose up -d postgres

The schema is built by running the real Alembic migration up to `head` once
per test session (and back down to `base` afterwards) — this is the same
migration `alembic upgrade head` runs in every other environment, so the
test suite is also a check that the migration itself is correct in both
directions. Each individual test runs inside its own transaction that is
rolled back at teardown, so tests never leak state into one another.
"""

import os
from collections.abc import Iterator

import fakeredis
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _database_url() -> str:
    return os.environ.get("TEST_DATABASE_URL", get_settings().test_database_url)


@pytest.fixture(scope="session")
def _migrated_schema() -> Iterator[None]:
    """Only triggered by tests that actually request the `db` fixture — pure
    Pydantic tests (test_schemas.py) never touch Postgres at all."""
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    cfg.set_main_option("sqlalchemy.url", _database_url())
    command.upgrade(cfg, "head")
    yield
    command.downgrade(cfg, "base")


@pytest.fixture(scope="session")
def engine(_migrated_schema: None) -> Engine:
    return create_engine(_database_url(), future=True)


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    connection = engine.connect()
    transaction = connection.begin()
    session = sessionmaker(bind=connection, future=True)()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def fake_redis() -> Iterator[fakeredis.FakeRedis]:
    """In-memory Redis stand-in — no server required. Used by OTP/rate-limit
    tests, which need Redis semantics (TTL, INCR, pipelines) but not
    Postgres."""
    client = fakeredis.FakeRedis(decode_responses=True)
    yield client
    client.close()


@pytest.fixture
def driver_logistics_enabled(monkeypatch) -> None:
    """Phase 25 — DRIVER_LOGISTICS_ENABLED defaults to False (see
    app/core/config.py), so every driver/delivery test needs this to
    exercise the still-fully-functional, just-gated-off driver system.
    A whole test *file* that's entirely about driver/delivery opts in once
    via `pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")`
    at module level; a file that mixes driver and non-driver tests requests
    it per-test instead."""
    get_settings.cache_clear()
    monkeypatch.setattr(get_settings(), "driver_logistics_enabled", True)
