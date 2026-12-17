import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

os.environ["DB_NAME"] = "atlas_test"

from app.database import get_engine, session
from app.main import app


@pytest.fixture
def db():
    with get_engine().connect() as connection:
        transaction = connection.begin()
        with Session(connection, join_transaction_mode="create_savepoint") as db:
            yield db
        transaction.rollback()


@pytest.fixture
def client(db):
    app.dependency_overrides[session] = lambda: db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
