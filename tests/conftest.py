"""
tests/conftest.py - Fixtures compartidas para toda la suite de pruebas de integración.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from store.api import app
from store.database import get_session
from store.rate_limit import limiter

@pytest.fixture(name="session")
def session_fixture():
    """Crea una base de datos SQLite en memoria limpia para cada test."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture(name="client")
def client_fixture(session: Session):
    """Inyecta la sesión de prueba en FastAPI y limpia los overrides al finalizar."""
    def get_session_override():
        return session

    app.dependency_overrides[get_session] = get_session_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()

@pytest.fixture(autouse=True)
def desactivar_rate_limit_en_tests():
    """Evita que slowapi bloquee los logins repetidos de TestClient durante pytest."""
    limiter.enabled = False
    yield
    limiter.enabled = True