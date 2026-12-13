import pytest

from chuvas_alerta.core.consulta import EntradaInvalida
from chuvas_alerta.core.webhook import VerificadorWebhook, assinar, validar_url_webhook

PUBLICO = lambda host: ["93.184.216.34"]  # noqa: E731


def test_url_publica_ok():
    assert validar_url_webhook("https://exemplo.com/hook", resolver=PUBLICO)


@pytest.mark.parametrize(
    "url",
    [
        "http://exemplo.com/hook",
        "https://localhost/hook",
        "https://127.0.0.1/hook",
        "https://10.0.0.5/hook",
        "https://192.168.1.1/hook",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/hook",
            "https://exemplo.com:8080/hook",
        "https://interno.local/hook",
        "https://exemplo.com/hook#frag",
    ],
)
def test_url_ssrf_bloqueada(url):
    with pytest.raises(EntradaInvalida):
        validar_url_webhook(url, resolver=PUBLICO)


def test_url_com_credenciais_bloqueada():
    url = "https://" + "usuario" + ":" + "senha" + "@exemplo.com/hook"
    with pytest.raises(EntradaInvalida):
        validar_url_webhook(url, resolver=PUBLICO)


def test_url_ipv6_invalida_nao_quebra():
    with pytest.raises(EntradaInvalida):
        validar_url_webhook("https://[[[[[[[[[[[[", resolver=PUBLICO)


def test_dns_para_ip_privado_bloqueado():
    with pytest.raises(EntradaInvalida):
        validar_url_webhook("https://rebind.exemplo.com/hook", resolver=lambda h: ["10.1.2.3"])


def test_assinatura_e_verificacao():
    corpo = b'{"evento":"alerta.novo"}'
    header = assinar("segredo", corpo, timestamp=1_000_000)
    v = VerificadorWebhook("segredo")
    assert v.verificar(header, corpo, "evt-1", agora=1_000_100)


def test_replay_mesmo_evento_bloqueado():
    corpo = b"{}"
    header = assinar("segredo", corpo, timestamp=1_000_000)
    v = VerificadorWebhook("segredo")
    assert v.verificar(header, corpo, "evt-1", agora=1_000_000)
    assert not v.verificar(header, corpo, "evt-1", agora=1_000_010)


def test_timestamp_velho_e_corpo_adulterado():
    corpo = b"{}"
    header = assinar("segredo", corpo, timestamp=1_000_000)
    v = VerificadorWebhook("segredo")
    assert not v.verificar(header, corpo, "evt-2", agora=1_001_000)
    assert not v.verificar(header, b'{"x":1}', "evt-3", agora=1_000_000)
    assert not v.verificar("lixo", corpo, "evt-4", agora=1_000_000)
