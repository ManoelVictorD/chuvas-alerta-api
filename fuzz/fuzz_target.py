"""Fuzzing (A46): CEP e payload de webhook nunca podem quebrar com entrada arbitrária."""

import sys

import atheris

sys.path.insert(0, "src")

from chuvas_alerta.core.consulta import EntradaInvalida, normalizar_cep  # noqa: E402
from chuvas_alerta.core.webhook import VerificadorWebhook, validar_url_webhook  # noqa: E402


def testar(dados: bytes) -> None:
    texto = dados.decode("utf-8", errors="ignore")[:600]
    try:
        cep = normalizar_cep(texto)
        assert len(cep) == 8 and cep.isdigit()
    except EntradaInvalida:
        # Entrada inválida é o resultado esperado do fuzz para CEP torto:
        # a rejeição nomeada prova o comportamento, nada a registrar.
        pass
    try:
        url = validar_url_webhook(texto, resolver=lambda host: ["93.184.216.34"])
        assert url.startswith("https://")
    except EntradaInvalida:
        # Idem para a URL do webhook: rejeitar com EntradaInvalida é o
        # comportamento sob teste, não uma falha escondida.
        pass
    verificador = VerificadorWebhook("segredo")
    assert verificador.verificar(texto, dados[:200], "evt-fuzz", agora=1_000_000) in (True, False)


if __name__ == "__main__":
    atheris.Setup(sys.argv, testar)
    atheris.Fuzz()
