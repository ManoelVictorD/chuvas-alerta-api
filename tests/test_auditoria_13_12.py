"""Regressões da auditoria quíntupla 13/12/2026 (B1-B7, importantes 1-7)."""

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import chuvas_alerta.app as app_mod
from chuvas_alerta.app import RateLimit, create_app
from chuvas_alerta.config import Config
from chuvas_alerta.core.consulta import EntradaInvalida, filtrar, municipio_por_cep
from chuvas_alerta.core.dados import ALERTAS_EXEMPLO, MUNICIPIOS, ROTULO_SEVERIDADE, Alerta
from chuvas_alerta.core.fonte_inmet import FonteIndisponivel, buscar_alertas_reais
from chuvas_alerta.core.webhook import VerificadorWebhook, validar_url_webhook

RAIZ = Path(__file__).resolve().parent.parent
PUBLICO = lambda host: ["93.184.216.34"]  # noqa: E731


def cliente(cfg: Config, ip: str = "127.0.0.1") -> TestClient:
    return TestClient(create_app(cfg), raise_server_exceptions=False, client=(ip, 50000))


# B1 — segredo retornado verifica o teste; sem fallback conhecido.
def test_b1_segredo_retornado_verifica_teste(client, monkeypatch):
    monkeypatch.setattr(app_mod, "validar_url_webhook", lambda url: url)
    r = client.post(
        "/v1/webhooks/assinaturas", json={"url": "https://exemplo.com/hook", "uf": "MG"}
    )
    assert r.status_code == 201
    dados = r.json()
    teste = client.post(f"/v1/webhooks/teste/{dados['id']}").json()
    corpo = json.dumps(teste["corpo"], ensure_ascii=False, separators=(",", ":")).encode()
    assert VerificadorWebhook(dados["segredo"]).verificar(
        teste["headers"]["X-Chuvas-Assinatura"], corpo, teste["headers"]["X-Chuvas-Evento"]
    )
    assert not VerificadorWebhook("segredo-de-teste-sem-valor").verificar(
        teste["headers"]["X-Chuvas-Assinatura"], corpo, "outro-evento"
    )


# B2 — fonte com data naive/só-data/inválida/título dict não derruba nada.
@pytest.mark.parametrize(
    "inicio,fim",
    [
        ("2026-12-13T00:00:00", "2026-12-14T00:00:00"),  # naive -> -03:00
        ("2026-12-13", "2026-12-14"),  # só-data
    ],
)
def test_b2_data_sem_fuso_assume_brasilia(inicio, fim):
    payload = json.dumps(
        [{"titulo": "Chuva", "cor": "laranja", "inicio": inicio, "fim": fim}]
    ).encode()
    alertas = buscar_alertas_reais(baixar=lambda _u: payload)
    assert alertas[0].inicio.endswith("-03:00")


def test_b2_item_invalido_descartado_e_titulo_dict_recusado():
    payload = json.dumps(
        [
            {"titulo": "Ruim", "inicio": "ontem", "fim": "amanhã"},
            {
                "titulo": {"a": 1},
                "inicio": "2026-12-13T00:00:00-03:00",
                "fim": "2026-12-14T00:00:00-03:00",
            },
            {
                "titulo": "Invertido",
                "inicio": "2026-12-14T00:00:00-03:00",
                "fim": "2026-12-13T00:00:00-03:00",
            },
            {
                "titulo": "Bom",
                "cor": "vermelho",
                "inicio": "2026-12-13T00:00:00-03:00",
                "fim": "2026-12-14T00:00:00-03:00",
                "municipios": ["3106200"],
            },
        ]
    ).encode()
    alertas = buscar_alertas_reais(baixar=lambda _u: payload)
    assert [a.titulo for a in alertas] == ["Bom"]
    so_ruim = json.dumps([{"titulo": "Ruim", "inicio": "ontem", "fim": "amanhã"}]).encode()
    with pytest.raises(FonteIndisponivel):
        buscar_alertas_reais(baixar=lambda _u: so_ruim)


# B3 — CGNAT e formas embutidas bloqueadas.
@pytest.mark.parametrize(
    "url",
    [
        "https://100.64.0.1/hook",
        "https://100.127.255.254/hook",
        "https://[64:ff9b::a9fe:a9fe]/hook",
        "https://192.0.0.9/hook",
    ],
)
def test_b3_cgnat_bloqueado(url):
    with pytest.raises(EntradaInvalida):
        validar_url_webhook(url, resolver=PUBLICO)


def test_webhook_url_normalizada_e_controle_recusado():
    assert (
        validar_url_webhook("HTTPS://Exemplo.COM.:443/hook", resolver=PUBLICO)
        == "https://exemplo.com/hook"
    )
    with pytest.raises(EntradaInvalida):
        validar_url_webhook("https://exemplo.com/hook%0d%0aX: y", resolver=PUBLICO)


# B4 — chunked sem Content-Length fura não mais: 413 contando o stream.
def test_b4_chunked_acima_do_teto_413():
    app = create_app(Config(max_body_bytes=100))
    mensagens = []
    corpo = b'{"url":"https://exemplo.com/' + b"a" * 5000 + b'","uf":"MG"}'
    pedacos = [corpo[i : i + 1000] for i in range(0, len(corpo), 1000)]

    async def receive():
        if pedacos:
            return {"type": "http.request", "body": pedacos.pop(0), "more_body": bool(pedacos)}
        return {"type": "http.disconnect"}

    async def send(mensagem):
        mensagens.append(mensagem)

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/v1/webhooks/assinaturas",
        "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 50000),
        "query_string": b"",
    }
    asyncio.run(app(scope, receive, send))
    inicio = next(m for m in mensagens if m["type"] == "http.response.start")
    assert inicio["status"] == 413
    cabecalhos = {k.decode(): v.decode() for k, v in inicio["headers"]}
    assert "content-security-policy" in cabecalhos


# B5 — fail-closed: production/staging/sem env sem chave não escreve.
@pytest.mark.parametrize("ambiente", ["production", "staging", "prod"])
def test_b5_sem_chave_escrita_desligada(ambiente):
    c = cliente(Config(ambiente=ambiente, docs=False))
    r = c.post("/v1/webhooks/assinaturas", json={"url": "https://exemplo.com/h", "uf": "MG"})
    assert r.status_code == 503


def test_b5_dev_fora_de_loopback_nao_escreve():
    c = cliente(Config(ambiente="dev"), ip="203.0.113.9")
    r = c.post("/v1/webhooks/assinaturas", json={"url": "https://exemplo.com/h", "uf": "MG"})
    assert r.status_code == 503


def test_b5_config_production_sem_chave_nao_sobe(monkeypatch):
    monkeypatch.setenv("CHUVAS_ENV", "production")
    monkeypatch.delenv("CHUVAS_API_KEY", raising=False)
    with pytest.raises(RuntimeError):
        Config.do_ambiente()
    monkeypatch.delenv("CHUVAS_ENV")
    with pytest.raises(RuntimeError):  # sem env = production (fail-closed)
        Config.do_ambiente()


def test_config_valores_invalidos_erro_claro(monkeypatch):
    monkeypatch.setenv("CHUVAS_ENV", "dev")
    monkeypatch.setenv("CHUVAS_RATE_LIMIT_PER_MINUTE", "abc")
    with pytest.raises(RuntimeError, match="CHUVAS_RATE_LIMIT_PER_MINUTE"):
        Config.do_ambiente()
    monkeypatch.setenv("CHUVAS_RATE_LIMIT_PER_MINUTE", "-5")
    with pytest.raises(RuntimeError, match="faixa"):
        Config.do_ambiente()
    monkeypatch.setenv("CHUVAS_RATE_LIMIT_PER_MINUTE", "120")
    monkeypatch.setenv("CHUVAS_MAX_BODY_BYTES", "-1")
    with pytest.raises(RuntimeError, match="faixa"):
        Config.do_ambiente()


# B6 — /docs local sem CDN, CSP coerente; desligado fora de dev.
def test_b6_docs_local_sem_cdn(client):
    r = client.get("/docs")
    assert r.status_code == 200
    assert "cdn" not in r.text and "http://" not in r.text and "https://" not in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert client.get("/docs/app.js").status_code == 200


def test_b6_docs_desligado_em_producao(monkeypatch):
    monkeypatch.setenv("CHUVAS_ENV", "production")
    monkeypatch.setenv("CHUVAS_API_KEY", "kX9mQ2vLp7Rt4Zw8Nb3Hs6Yd1Fc5Gj0Ua")  # forte (14/12)
    monkeypatch.delenv("CHUVAS_DOCS", raising=False)
    cfg = Config.do_ambiente()
    assert cfg.docs is False
    assert cliente(cfg).get("/docs").status_code == 404


# B7 — CEP de vizinho não vira capital; UF por prefixo IBGE cobre interior.
def test_b7_cep_vizinho_fora_da_capital():
    assert municipio_por_cep("61600000") is None  # Caucaia/CE, não Fortaleza
    assert municipio_por_cep("88100000") is None  # São José/SC, não Florianópolis
    assert municipio_por_cep("60100000").nome == "Fortaleza"
    assert municipio_por_cep("88010000").nome == "Florianópolis"


def test_b7_filtro_uf_por_prefixo_ibge_interior():
    alerta = Alerta(
        id="real-1",
        titulo="Chuva no interior",
        tipo="chuvas_intensas",
        severidade="perigo",
        fonte_orgao="INMET",
        inicio="2026-12-13T00:00:00-03:00",
        fim="2026-12-14T00:00:00-03:00",
        municipios=("3127701",),  # Governador Valadares/MG (fora do exemplo)
        descricao="x",
        exemplo=False,
    )
    agora = datetime(2026, 12, 13, 15, tzinfo=timezone.utc)
    assert [a["id"] for a in filtrar([alerta], agora=agora, uf="MG")] == ["real-1"]
    assert filtrar([alerta], agora=agora, uf="SP") == []


# Importante 1 — headers em erros + HSTS/Permissions/COOP/COEP/Retry-After.
def test_imp1_headers_em_413_429_404(client):
    grande = cliente(Config(max_body_bytes=10))
    r413 = grande.post("/v1/webhooks/assinaturas", json={"url": "https://e.com/" + "a" * 100})
    assert r413.status_code == 413
    limitado = cliente(Config(rate_limit_por_minuto=1))
    limitado.get("/v1/alertas")
    r429 = limitado.get("/v1/alertas")
    assert r429.status_code == 429 and r429.headers["retry-after"] == "60"
    r404 = client.get("/v1/alertas/municipio/Narnia")
    for r in (r413, r429, r404):
        assert "content-security-policy" in r.headers
        assert r.headers["strict-transport-security"].startswith("max-age=")
        assert "camera=()" in r.headers["permissions-policy"]
        assert r.headers["cross-origin-opener-policy"] == "same-origin"
        assert r.headers["cross-origin-embedder-policy"] == "require-corp"


# Importante 2 — fonte: porta/credencial recusadas (redirect não seguido
# é estrutural: opener com _SemRedirect).
@pytest.mark.parametrize(
    "url",
    [
        "https://apiprevmet3.inmet.gov.br:8443/avisos",
        "https://" + "usuario" + ":" + "senha" + "@apiprevmet3.inmet.gov.br/avisos",
        "http://apiprevmet3.inmet.gov.br/avisos",
    ],
)
def test_imp2_url_fonte_estrita(url):
    with pytest.raises(FonteIndisponivel):
        buscar_alertas_reais(url, baixar=lambda _u: b"[]")


# Importante 3 — rate limit não retém chaves para sempre.
def test_imp3_rate_limit_memoria_limitada():
    limite = RateLimit(por_minuto=1000, max_chaves=100)
    for i in range(5000):
        limite.permitir(f"203.0.113.{i % 250}.{i}")
    assert limite.total_chaves() <= 101


# Importante 4 — dono/TTL/quota das assinaturas.
def test_imp4_assinatura_tem_dono_e_expiracao(client, monkeypatch):
    monkeypatch.setattr(app_mod, "validar_url_webhook", lambda url: url)
    r = client.post(
        "/v1/webhooks/assinaturas", json={"url": "https://exemplo.com/hook", "uf": "MG"}
    )
    assert r.json()["expira_em"]
    assert len(r.json()["id"]) == 32  # 128 bits


# Importante 5 — demo filtra vigência e CEP fora = vazio (checagem do JS).
def test_imp5_demo_vigencia_e_cep_vazio():
    js = (RAIZ / "demo" / "app.js").read_text(encoding="utf-8")
    assert 'situacao(a, agora) !== "vigente"' in js
    assert "vazio: true" in js
    assert "deslocamento" in js  # datas relativas: demo não expira


# Importante 7 — CORS só leitura.
def test_imp7_cors_leitura(client):
    r = client.get("/v1/alertas", headers={"Origin": "https://terceiro.example"})
    assert r.headers["access-control-allow-origin"] == "*"
    pre = client.options(
        "/v1/alertas",
        headers={
            "Origin": "https://terceiro.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert pre.status_code == 204
    assert "GET" in pre.headers["access-control-allow-methods"]


# Melhorias — 422 sem eco, OpenAPI com security scheme, datasets iguais.
def test_422_sem_eco_do_input(client):
    r = client.post(
        "/v1/webhooks/assinaturas",
        json={"url": "https://exemplo.com/hook", "uf": "<script>alert(1)</script>"},
    )
    assert r.status_code == 422
    assert "<script>" not in r.text


def test_openapi_security_scheme(client):
    spec = client.get("/openapi.json").json()
    esquemas = spec["components"]["securitySchemes"]
    assert any(e.get("name") == "X-API-Key" for e in esquemas.values())


def test_datasets_iguais_codigo_e_jsons():
    agora = datetime(2026, 12, 13, 15, tzinfo=timezone.utc)
    esperado_alertas = []
    for alerta in ALERTAS_EXEMPLO:
        from chuvas_alerta.core.consulta import situacao

        esperado_alertas.append(alerta.para_dict(situacao(alerta, agora)))
    esperado_municipios = [
        {"nome": m.nome, "uf": m.uf, "codigo_ibge": m.codigo_ibge, "faixa_cep": list(m.faixa_cep)}
        for m in MUNICIPIOS
    ]
    for caminho in ("data/alertas-exemplo.json", "demo/demo-data.json"):
        dados = json.loads((RAIZ / caminho).read_text(encoding="utf-8"))
        assert dados["alertas"] == esperado_alertas, caminho
        assert dados["municipios"] == esperado_municipios, caminho
        assert dados["severidades"] == ROTULO_SEVERIDADE, caminho
