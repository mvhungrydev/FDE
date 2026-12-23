import psycopg
import pytest
from sqlalchemy import create_engine

from sqlgym import DATABASE_URL


@pytest.fixture(scope="session")
def conn():
    """One connection for the whole test run, in UTC so dates match the answer key."""
    try:
        connection = psycopg.connect(DATABASE_URL, options="-c timezone=UTC", autocommit=True)
    except psycopg.OperationalError as exc:
        pytest.exit(
            f"Can't reach Postgres at {DATABASE_URL}. Is `docker compose up -d` running?\n{exc}"
        )
    yield connection
    connection.close()


@pytest.fixture(scope="session")
def engine():
    url = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)
    eng = create_engine(url, connect_args={"options": "-c timezone=UTC"})
    yield eng
    eng.dispose()
