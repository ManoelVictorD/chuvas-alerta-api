def test_health_e_raiz(client):
    assert client.get("/health").json()["status"] == "ok"
    raiz = client.get("/").json()
    assert raiz["nome"] == "chuvas-alerta-api"
    assert "EXEMPLO" in raiz["aviso"]


def test_openapi_documentado(client):
    spec = client.get("/openapi.json").json()
    assert "/v1/alertas/cep/{cep}" in spec["paths"]
    assert "/v1/webhooks/assinaturas" in spec["paths"]


def test_alertas_rotulados_como_exemplo(client):
    corpo = client.get("/v1/alertas").json()
    assert corpo["fonte"] == "exemplo"
    assert corpo["dados_de_exemplo"] is True
    assert "40199" in corpo["aviso"]


def test_por_cep(client):
    corpo = client.get("/v1/alertas/cep/30130-010").json()
    assert corpo["municipio"]["nome"] == "Belo Horizonte"


def test_cep_invalido_422(client):
    assert client.get("/v1/alertas/cep/abc").status_code == 422


def test_cep_fora_da_cobertura(client):
    corpo = client.get("/v1/alertas/cep/99999-999").json()
    assert corpo["quantidade"] == 0
    assert "40199" in corpo["mensagem"]


def test_por_municipio_e_404(client):
    assert client.get("/v1/alertas/municipio/Sao Paulo").status_code == 200
    assert client.get("/v1/alertas/municipio/Narnia").status_code == 404


def test_uf_invalida(client):
    assert client.get("/v1/alertas", params={"uf": "XX"}).status_code == 422


def test_historico_e_severidades(client):
    assert client.get("/v1/historico").json()["quantidade"] == 4
    assert "grande_perigo" in client.get("/v1/severidades").json()["severidades"]


def test_headers_de_seguranca(client):
    r = client.get("/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_assinatura_webhook_ssrf(client):
    r = client.post("/v1/webhooks/assinaturas", json={"url": "https://127.0.0.1/hook", "uf": "MG"})
    assert r.status_code == 422


def test_assinatura_e_teste(client, monkeypatch):
    import chuvas_alerta.app as app_mod

    monkeypatch.setattr(app_mod, "validar_url_webhook", lambda url: url)
    r = client.post(
        "/v1/webhooks/assinaturas", json={"url": "https://exemplo.com/hook", "cep": "30130-010"}
    )
    assert r.status_code == 201
    dados = r.json()
    assert dados["segredo"]
    teste = client.post(f"/v1/webhooks/teste/{dados['id']}").json()
    assert teste["headers"]["X-Chuvas-Assinatura"].startswith("t=")
    assert teste["corpo"]["dados_de_exemplo"] is True
    assert client.delete(f"/v1/webhooks/assinaturas/{dados['id']}").json()["removida"]
    assert client.delete(f"/v1/webhooks/assinaturas/{dados['id']}").status_code == 404
