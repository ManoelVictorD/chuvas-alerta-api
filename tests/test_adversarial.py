from fastapi.testclient import TestClient

from chuvas_alerta.app import create_app
from chuvas_alerta.config import Config


def test_corpo_grande_413():
    client = TestClient(create_app(Config(max_body_bytes=10)), raise_server_exceptions=False)
    r = client.post(
        "/v1/webhooks/assinaturas", json={"url": "https://exemplo.com/" + "a" * 100, "uf": "MG"}
    )
    assert r.status_code == 413


def test_rate_limit_429():
    client = TestClient(create_app(Config(rate_limit_por_minuto=3)), raise_server_exceptions=False)
    codigos = [client.get("/v1/alertas").status_code for _ in range(5)]
    assert 429 in codigos


def test_api_key_exigida_quando_configurada():
    client = TestClient(create_app(Config(api_key="chave-de-teste")), raise_server_exceptions=False)
    r = client.post("/v1/webhooks/assinaturas", json={"url": "https://127.0.0.1/x", "uf": "MG"})
    assert r.status_code == 401


def test_entrada_hostil_nao_quebra(client):
    for caminho in ["/v1/alertas/cep/%3Cscript%3E", "/v1/alertas/municipio/" + "a" * 500]:
        assert client.get(caminho).status_code in (404, 422)
    r = client.post("/v1/webhooks/assinaturas", json={"url": "javascript:alert(1)", "uf": "MG"})
    assert r.status_code in (422,)
