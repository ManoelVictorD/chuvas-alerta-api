"""ESP-14 (ISTQB 4.2.3, 2026-12-25): tabela de decisão de filtrar.

Condições: alerta vigente, somente_vigentes ligado, severidade mínima
atendida e município ou UF correspondente. Cobertura medida: 8/8
colunas viáveis executadas abaixo. Também prova ESP-11: injeção no
cabeçalho Host sem reflexo na resposta (OWASP WSTG-INPV-17).
"""

from datetime import datetime, timezone

import pytest

from chuvas_alerta.core.consulta import EntradaInvalida, filtrar
from chuvas_alerta.core.dados import Alerta

AGORA = datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)


def alerta(
    id_,
    severidade="perigo",
    inicio="2026-12-25T10:00:00-03:00",
    fim="2026-12-25T22:00:00-03:00",
    municipios=("3106200",),
):
    return Alerta(
        id=id_,
        titulo="Chuvas intensas",
        tipo="chuvas_intensas",
        severidade=severidade,
        fonte_orgao="INMET",
        inicio=inicio,
        fim=fim,
        municipios=municipios,
        descricao="Descrição do alerta de teste.",
    )


def ids(resultado):
    return [item["id"] for item in resultado]


def test_coluna_1_vigente_que_passa_em_tudo():
    resultado = filtrar(
        [alerta("a1")],
        agora=AGORA,
        municipio_ibge="3106200",
        uf="MG",
        severidade_minima="perigo_potencial",
    )
    assert ids(resultado) == ["a1"]
    assert resultado[0]["situacao"] == "vigente"


def test_coluna_2_encerrado_escondido_por_padrao():
    encerrado = alerta("a2", fim="2026-12-25T11:00:00-03:00")
    assert filtrar([encerrado], agora=AGORA) == []


def test_coluna_3_encerrado_mostrado_sem_somente_vigentes():
    encerrado = alerta("a3", fim="2026-12-25T11:00:00-03:00")
    resultado = filtrar([encerrado], agora=AGORA, somente_vigentes=False)
    assert ids(resultado) == ["a3"]
    assert resultado[0]["situacao"] == "encerrado"


def test_coluna_4_severidade_abaixo_do_minimo():
    fraco = alerta("a4", severidade="perigo_potencial")
    assert filtrar([fraco], agora=AGORA, severidade_minima="grande_perigo") == []


def test_coluna_5_municipio_fora_do_alerta():
    assert filtrar([alerta("a5")], agora=AGORA, municipio_ibge="3550308") == []


def test_coluna_6_uf_fora_do_alerta():
    assert filtrar([alerta("a6")], agora=AGORA, uf="SP") == []


def test_coluna_7_severidade_invalida_recusada():
    with pytest.raises(EntradaInvalida):
        filtrar([alerta("a7")], agora=AGORA, severidade_minima="vermelho")


def test_coluna_8_vigencia_ilegivel_nao_derruba_a_lista():
    quebrado = alerta("a8", inicio="não é data", fim="também não")
    resultado = filtrar([quebrado, alerta("a9")], agora=AGORA)
    assert ids(resultado) == ["a9"]


def test_esp11_host_externo_nao_aparece_na_resposta(client):
    cabecalhos = {"host": "evil.example", "x-forwarded-host": "evil.example"}
    for rota in ("/", "/openapi.json", "/v1/alertas"):
        resposta = client.get(rota, headers=cabecalhos)
        assert "evil.example" not in resposta.text
        assert all("evil.example" not in valor for valor in resposta.headers.values())
        assert resposta.headers.get("cache-control") == "no-store"
