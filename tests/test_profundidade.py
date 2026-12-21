"""Profundidade (auditoria 13/12, frente 3): fronteiras de vigência,
ordenação/limites, cifra de segredo, anti-replay, SSRF por resolver,
conversão da fonte, config e CLI — bordas que a suíte original não cobria."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from chuvas_alerta.app import Assinaturas, RateLimit
from chuvas_alerta.cli import main
from chuvas_alerta.config import Config
from chuvas_alerta.core.consulta import (
    EntradaInvalida,
    buscar_municipios,
    filtrar,
    historico,
    municipio_por_cep,
    normalizar_cep,
    normalizar_uf,
    situacao,
)
from chuvas_alerta.core.dados import Alerta
from chuvas_alerta.core.fonte_inmet import FonteIndisponivel, buscar_alertas_reais
from chuvas_alerta.core.webhook import (
    VerificadorWebhook,
    assinar,
    cifrar_segredo,
    decifrar_segredo,
    validar_url_webhook,
)

AGORA = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


def alerta(
    id="a1",
    severidade="perigo",
    inicio="2026-12-13T00:00:00-03:00",
    fim="2026-12-14T00:00:00-03:00",
    municipios=("3106200",),
):
    return Alerta(
        id=id,
        titulo="Chuva",
        tipo="chuvas_intensas",
        severidade=severidade,
        fonte_orgao="INMET",
        inicio=inicio,
        fim=fim,
        municipios=municipios,
        descricao="d",
        exemplo=False,
    )


# --- consulta: vigência e filtros ---


def test_situacao_fronteiras_exatas():
    a = alerta(inicio="2026-12-13T09:00:00-03:00", fim="2026-12-13T15:00:00-03:00")
    assert situacao(a, AGORA) == "vigente"  # 12:00Z = 09:00-03:00, início exato
    fim = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)  # 15:00-03:00
    assert situacao(a, fim) == "vigente"
    assert situacao(a, fim + timedelta(seconds=1)) == "encerrado"
    assert situacao(a, AGORA - timedelta(seconds=1)) == "futuro"


def test_filtrar_ordena_severidade_e_fim_e_inclui_nao_vigentes():
    alertas = [
        alerta("fraco", "perigo_potencial", fim="2026-12-13T20:00:00-03:00"),
        alerta("forte-longe", "grande_perigo", fim="2026-12-20T00:00:00-03:00"),
        alerta("forte-perto", "grande_perigo", fim="2026-12-14T00:00:00-03:00"),
        alerta(
            "futuro",
            "grande_perigo",
            inicio="2027-01-01T00:00:00-03:00",
            fim="2027-01-02T00:00:00-03:00",
        ),
    ]
    vigentes = filtrar(alertas, agora=AGORA)
    assert [a["id"] for a in vigentes] == ["forte-perto", "forte-longe", "fraco"]
    todos = filtrar(alertas, agora=AGORA, somente_vigentes=False)
    assert "futuro" in [a["id"] for a in todos]
    assert filtrar(alertas, agora=AGORA, severidade_minima="grande_perigo") != []
    assert all(
        a["severidade"] == "grande_perigo"
        for a in filtrar(alertas, agora=AGORA, severidade_minima="grande_perigo")
    )


def test_filtrar_severidade_invalida_e_alerta_quebrado_descartado():
    with pytest.raises(EntradaInvalida):
        filtrar([], agora=AGORA, severidade_minima="catastrofe")
    quebrado = alerta("quebrado", inicio="não é data", fim="também não")
    assert filtrar([quebrado, alerta("ok")], agora=AGORA)[0]["id"] == "ok"
    assert [a["id"] for a in historico([quebrado, alerta("ok")], agora=AGORA)] == ["ok"]


def test_historico_limite_clamp_e_ordem():
    alertas = [
        alerta(
            f"a{i}", inicio=f"2026-12-{10 + i:02d}T00:00:00-03:00", fim="2026-12-20T00:00:00-03:00"
        )
        for i in range(5)
    ]
    assert len(historico(alertas, agora=AGORA, limite=0)) == 1
    assert len(historico(alertas, agora=AGORA, limite=999)) == 5
    ordem = [a["id"] for a in historico(alertas, agora=AGORA)]
    assert ordem == sorted(ordem, reverse=True)  # início mais recente primeiro


def test_normalizar_cep_uf_e_municipio_bordas():
    assert normalizar_cep(" 30130-010 ") == "30130010"
    for ruim in ["3013001", "301300100", "3013O-010", "", None, 30130010]:
        with pytest.raises(EntradaInvalida):
            normalizar_cep(ruim)
    assert normalizar_uf(" mg ") == "MG"
    for ruim in ["XX", "M", "MGX", "", None]:
        with pytest.raises(EntradaInvalida):
            normalizar_uf(ruim)
    # Fronteiras da faixa de CEP da capital
    assert municipio_por_cep("30000000").nome == "Belo Horizonte"
    assert municipio_por_cep("31999999").nome == "Belo Horizonte"
    assert municipio_por_cep("32000000") is None


def test_buscar_municipios_tamanho_e_filtro_uf():
    with pytest.raises(EntradaInvalida):
        buscar_municipios("a")
    with pytest.raises(EntradaInvalida):
        buscar_municipios("x" * 81)
    with pytest.raises(EntradaInvalida):
        buscar_municipios(None)
    assert buscar_municipios("belo horizonte")[0].uf == "MG"
    assert buscar_municipios("sao paulo", "SP")[0].nome == "São Paulo"
    assert buscar_municipios("sao paulo", "MG") == []
    assert buscar_municipios("cidade inexistente") == []


# --- webhook: cifra, replay, SSRF ---


def test_cifra_segredo_roundtrip_e_adulteracao():
    chave = b"k" * 32
    guardado = cifrar_segredo(chave, "segredo-com-acentuação-123")
    assert "segredo" not in guardado
    assert decifrar_segredo(chave, guardado) == "segredo-com-acentuação-123"
    assert decifrar_segredo(b"outra-chave-32-bytes-exatamente!", guardado) is None
    adulterado = guardado[:-4] + ("AAAA" if not guardado.endswith("AAAA") else "BBBB")
    assert decifrar_segredo(chave, adulterado) is None
    assert decifrar_segredo(chave, "não é base64!!") is None
    assert decifrar_segredo(chave, "") is None
    # Nonce aleatório: mesma entrada, saídas diferentes
    assert cifrar_segredo(chave, "x") != cifrar_segredo(chave, "x")


def test_verificador_janela_e_header_malformado():
    v = VerificadorWebhook("segredo")
    corpo = b'{"evento":"alerta"}'
    agora = 1_800_000_000
    assert v.verificar(assinar("segredo", corpo, agora), corpo, "ev1", agora=agora)
    # Futuro além da janela de 5 min também é recusado
    assert not v.verificar(assinar("segredo", corpo, agora + 301), corpo, "ev2", agora=agora)
    assert v.verificar(assinar("segredo", corpo, agora + 300), corpo, "ev3", agora=agora)
    for header in ["", "lixo", "t=abc,v1=00", "v1=00", "t=1800000000"]:
        assert not v.verificar(header, corpo, "evx", agora=agora)
    # Segredo errado nunca verifica
    assert not v.verificar(assinar("outro", corpo, agora), corpo, "ev4", agora=agora)


def test_verificador_capacidade_evicta_mais_antigo():
    v = VerificadorWebhook("s", capacidade=2)
    agora = 1_800_000_000
    for i in range(3):
        assert v.verificar(assinar("s", b"c", agora), b"c", f"ev{i}", agora=agora)
    assert not v.verificar(assinar("s", b"c", agora), b"c", "ev2", agora=agora)  # replay
    # ev0 foi evictado: aceita de novo (limite documentado da memória)
    assert v.verificar(assinar("s", b"c", agora), b"c", "ev0", agora=agora)


def test_validar_url_resolver_e_normalizacao():
    ok = lambda host: ["93.184.216.34"]  # noqa: E731
    assert (
        validar_url_webhook("HTTPS://Exemplo.COM.:443/hook?x=1", resolver=ok)
        == "https://exemplo.com/hook?x=1"
    )
    assert validar_url_webhook("https://exemplo.com", resolver=ok) == "https://exemplo.com/"
    with pytest.raises(EntradaInvalida):
        validar_url_webhook("https://exemplo.com/hook", resolver=lambda h: [])
    with pytest.raises(EntradaInvalida):  # um IP privado entre públicos bloqueia
        validar_url_webhook(
            "https://exemplo.com/hook", resolver=lambda h: ["93.184.216.34", "10.0.0.1"]
        )
    for ruim in [
        "https://exemplo.com:8443/hook",
        "https://exemplo.com/hook#frag",
        "https://" + "user" + ":" + "pass" + "@" + "exemplo.com/hook",
        "http://exemplo.com/hook",
        "https://foo.local/hook",
        "https://foo.internal/hook",
        "https://localhost/hook",
        "curta",
        None,
    ]:
        with pytest.raises(EntradaInvalida):
            validar_url_webhook(ruim, resolver=ok)


# --- fonte INMET: conversão defensiva ---


def _fonte(itens):
    return lambda url: json.dumps(itens).encode()


def test_fonte_cores_severidade_e_municipios():
    itens = [
        {
            "titulo": "Chuvas intensas",
            "cor": "Vermelho",
            "inicio": "2026-12-13T00:00:00-03:00",
            "fim": "2026-12-14T00:00:00-03:00",
            "municipios": [{"geocode": "3106200"}, 3550308, "3106200", "123", None, {"x": 1}],
            "id": 12345,
        },
        {
            "evento": "Tempestade",
            "severidade": "desconhecida",
            "data_inicio": "2026-12-13",
            "data_fim": "2026-12-13",
        },
    ]
    alertas = buscar_alertas_reais(baixar=_fonte(itens))
    assert alertas[0].severidade == "grande_perigo"
    assert alertas[0].municipios == ("3106200", "3550308")  # dedup + inválidos fora
    assert alertas[0].id == "12345"
    assert alertas[0].exemplo is False
    assert alertas[1].titulo == "Tempestade"
    assert alertas[1].severidade == "perigo_potencial"  # desconhecida cai no menor
    assert alertas[1].id == "inmet-1"


def test_fonte_formatos_e_falhas():
    assert buscar_alertas_reais(baixar=_fonte([])) == []
    assert buscar_alertas_reais(baixar=_fonte({"avisos": []})) == []
    with pytest.raises(FonteIndisponivel):
        buscar_alertas_reais(baixar=_fonte({"outra": []}))
    with pytest.raises(FonteIndisponivel):
        buscar_alertas_reais(baixar=lambda url: b"\xff\xfe nao utf8")
    with pytest.raises(FonteIndisponivel):
        buscar_alertas_reais(baixar=lambda url: (_ for _ in ()).throw(OSError("rede")))
    with pytest.raises(FonteIndisponivel):  # só item inválido = indisponível
        buscar_alertas_reais(baixar=_fonte([{"sem": "titulo"}, 42, None]))
    # Um válido entre inválidos sobrevive
    itens = [
        {"sem": "titulo"},
        {"titulo": "Ok", "inicio": "2026-12-13T00:00:00-03:00", "fim": "2026-12-13T00:00:00-03:00"},
    ]
    assert len(buscar_alertas_reais(baixar=_fonte(itens))) == 1


# --- app: rate limit, assinaturas, endpoints nas bordas ---


def test_rate_limit_janela_e_chaves():
    limite = RateLimit(por_minuto=2, max_chaves=3)
    assert limite.permitir("a") and limite.permitir("a")
    assert not limite.permitir("a")
    assert limite.permitir("b")  # chave diferente não herda o bloqueio
    for chave in ["c", "d", "e", "f"]:
        limite.permitir(chave)
    assert limite.total_chaves() <= 3  # memória limitada (LRU)


def test_assinaturas_quota_expiracao_e_dono():
    loja = Assinaturas(capacidade=2, ttl_segundos=60)
    dono = "dono-1"
    a = loja.criar({"dono": dono, "url": "https://exemplo.com"})
    loja.criar({"dono": "dono-2", "url": "https://exemplo.com"})
    with pytest.raises(Exception) as exc:  # capacidade total
        loja.criar({"dono": "dono-3", "url": "https://exemplo.com"})
    assert exc.value.status_code == 429
    assert loja.obter(a["id"], dono) is not None
    assert loja.obter(a["id"], "dono-2") is None  # outro dono = não existe
    assert loja.remover(a["id"], "dono-2") is False
    assert loja.remover(a["id"], dono) is True
    assert loja.obter(a["id"], dono) is None
    expirada = Assinaturas(capacidade=10, ttl_segundos=-1)
    item = expirada.criar({"dono": dono, "url": "https://exemplo.com"})
    assert expirada.obter(item["id"], dono) is None


def test_endpoints_bordas(client):
    assert client.get("/v1/historico", params={"limite": 0}).status_code == 422
    assert client.get("/v1/historico", params={"limite": 201}).status_code == 422
    assert client.get("/v1/historico", params={"limite": 1}).status_code == 200
    assert client.get("/v1/alertas", params={"severidade_minima": "x"}).status_code == 422
    assert client.get("/v1/alertas/municipio/a").status_code == 422
    assert client.get("/health").json()["status"] == "ok"
    r = client.post("/v1/alertas")  # método errado: 405 com headers de segurança
    assert r.status_code == 405
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert client.get("/rota-inexistente").status_code == 404


def test_webhook_criar_validacoes(client, monkeypatch):
    monkeypatch.setattr(
        "chuvas_alerta.core.webhook._resolver_padrao", lambda host: ["93.184.216.34"]
    )
    base = {"url": "https://exemplo.com/hook"}
    # Sem cep nem uf
    assert client.post("/v1/webhooks/assinaturas", json=base).status_code == 422
    # Severidade inválida
    r = client.post(
        "/v1/webhooks/assinaturas", json={**base, "uf": "MG", "severidade_minima": "catastrofe"}
    )
    assert r.status_code == 422
    # CEP inválido
    r = client.post("/v1/webhooks/assinaturas", json={**base, "cep": "123"})
    assert r.status_code == 422
    # URL curta demais (schema) e campo extra não quebra
    assert (
        client.post("/v1/webhooks/assinaturas", json={"url": "https://x", "uf": "MG"}).status_code
        == 422
    )
    # Delete/teste de id inexistente = 404 (não vaza existência)
    assert client.delete("/v1/webhooks/assinaturas/naoexiste").status_code == 404
    assert client.post("/v1/webhooks/teste/naoexiste").status_code == 404


def test_cors_preflight_escrita_nao_liberado(client):
    r = client.options(
        "/v1/webhooks/assinaturas",
        headers={
            "Origin": "https://site.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert r.headers.get("access-control-allow-origin") is None
    r = client.options(
        "/v1/alertas",
        headers={
            "Origin": "https://site.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert r.status_code == 204
    assert r.headers.get("access-control-allow-origin") == "*"


# --- config e CLI ---


def test_config_booleanos_e_inteiros(monkeypatch):
    monkeypatch.setenv("CHUVAS_ENV", "dev")
    monkeypatch.setenv("CHUVAS_FONTE_REAL", "sim")
    monkeypatch.setenv("CHUVAS_RATE_LIMIT_PER_MINUTE", "1")
    cfg = Config.do_ambiente()
    assert cfg.usar_fonte_real is True
    assert cfg.rate_limit_por_minuto == 1
    assert cfg.dev is True
    monkeypatch.setenv("CHUVAS_FONTE_REAL", "talvez")
    with pytest.raises(RuntimeError):
        Config.do_ambiente()
    monkeypatch.setenv("CHUVAS_FONTE_REAL", "false")
    monkeypatch.setenv("CHUVAS_RATE_LIMIT_PER_MINUTE", "0")
    with pytest.raises(RuntimeError):
        Config.do_ambiente()
    monkeypatch.setenv("CHUVAS_RATE_LIMIT_PER_MINUTE", "abc")
    with pytest.raises(RuntimeError):
        Config.do_ambiente()


def test_cli_municipio_uf_e_erros(capsys):
    assert main(["municipio", "Belo Horizonte"]) == 0
    assert "Belo Horizonte/MG" in capsys.readouterr().out
    assert main(["municipio", "Cidade Inexistente"]) == 1
    assert main(["uf", "MG"]) == 0
    assert "EXEMPLO" in capsys.readouterr().out
    assert main(["uf", "XX"]) == 2
    assert main(["cep", "99999-999"]) == 0
    assert "40199" in capsys.readouterr().out
    assert main([]) == 0  # sem comando: ajuda
