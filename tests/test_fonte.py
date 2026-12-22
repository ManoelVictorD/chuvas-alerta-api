import json

import pytest

from chuvas_alerta.core.fonte_inmet import FonteIndisponivel, buscar_alertas_reais


def test_fonte_real_converte():
    payload = json.dumps(
        [
            {
                "id": 123,
                "titulo": "Chuvas intensas",
                "cor": "laranja",
                "inicio": "2026-12-13T00:00:00-03:00",
                "fim": "2026-12-14T00:00:00-03:00",
                "municipios": [{"geocode": "3106200"}, {"geocode": "lixo"}],
                "descricao": "risco",
            }
        ]
    ).encode()
    alertas = buscar_alertas_reais(baixar=lambda url: payload)
    assert alertas[0].severidade == "perigo"
    assert alertas[0].exemplo is False
    assert alertas[0].municipios == ("3106200",)


def test_fonte_fora_da_allowlist():
    with pytest.raises(FonteIndisponivel):
        buscar_alertas_reais("https://evil.example.com/avisos", baixar=lambda _u: b"[]")


def test_fonte_lixo_vira_indisponivel():
    with pytest.raises(FonteIndisponivel):
        buscar_alertas_reais(baixar=lambda _u: b"<html>erro</html>")
    with pytest.raises(FonteIndisponivel):
        buscar_alertas_reais(baixar=lambda _u: b'{"outra": 1}')
