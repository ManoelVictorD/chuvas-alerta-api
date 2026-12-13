import pytest
from fastapi.testclient import TestClient

from chuvas_alerta.app import create_app
from chuvas_alerta.config import Config


@pytest.fixture()
def client() -> TestClient:
    return TestClient(
        create_app(Config()), raise_server_exceptions=False, client=("127.0.0.1", 50000)
    )
