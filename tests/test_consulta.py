from datetime import datetime, timezone

import pytest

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
from chuvas_alerta.core.dados import ALERTAS_EXEMPLO

AGORA = datetime(2026, 12, 13, 15, 0, tzinfo=timezone.utc)


def test_cep_com_e_sem_hifen():
    assert normalizar_cep("30130-010") == "30130010"
    assert normalizar_cep("01310100") == "01310100"


@pytest.mark.parametrize("cep", ["", "123", "3013001a", "30130--010", "30130 010", "x" * 30])
def test_cep_invalido(cep):
    with pytest.raises(EntradaInvalida):
        normalizar_cep(cep)


def test_uf_valida_e_invalida():
    assert normalizar_uf("mg") == "MG"
    with pytest.raises(EntradaInvalida):
        normalizar_uf("XX")


def test_municipio_por_cep():
    assert municipio_por_cep("30130010").nome == "Belo Horizonte"
    assert municipio_por_cep("99999999") is None


def test_buscar_municipio_sem_acento():
    assert buscar_municipios("sao paulo")[0].uf == "SP"
    assert buscar_municipios("florianopolis")[0].codigo_ibge == "4205407"
    assert buscar_municipios("belo", uf="SP") == []


def test_situacao_vigente_e_encerrado():
    assert situacao(ALERTAS_EXEMPLO[0], AGORA) == "vigente"
    assert situacao(ALERTAS_EXEMPLO[3], AGORA) == "encerrado"


def test_filtrar_vigentes_ordena_por_severidade():
    resultado = filtrar(ALERTAS_EXEMPLO, agora=AGORA)
    assert [a["id"] for a in resultado] == ["exemplo-003", "exemplo-001", "exemplo-002"]
    assert all(a["dados_de_exemplo"] for a in resultado)


def test_filtrar_por_uf_e_severidade():
    assert [a["id"] for a in filtrar(ALERTAS_EXEMPLO, agora=AGORA, uf="MG")] == ["exemplo-001"]
    assert (
        filtrar(ALERTAS_EXEMPLO, agora=AGORA, severidade_minima="grande_perigo")[0]["id"]
        == "exemplo-003"
    )
    with pytest.raises(EntradaInvalida):
        filtrar(ALERTAS_EXEMPLO, agora=AGORA, severidade_minima="critico")


def test_historico_inclui_encerrados():
    hist = historico(ALERTAS_EXEMPLO, agora=AGORA)
    assert len(hist) == 4
    assert any(a["situacao"] == "encerrado" for a in hist)
