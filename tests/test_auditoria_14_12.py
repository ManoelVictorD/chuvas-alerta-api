"""Regressões da auditoria quíntupla de 14/12/2026 (A69, um teste por achado).

1. força mínima das chaves fail-closed em produção;
2. cache stale sinalizado (idade/stale/degradado, teto, carimbo não renova);
3. despachante de webhook (fila, retry/backoff, HMAC, 4xx não repete);
6. fetch fora do lock (single-flight: quem tem dado não espera a fonte).
"""

from __future__ import annotations

import secrets
import threading
import time

import pytest

from chuvas_alerta.config import Config, chave_forte
from chuvas_alerta.core.cache import CacheAlertas
from chuvas_alerta.core.despachante import DespachanteWebhook
from chuvas_alerta.core.webhook import VerificadorWebhook


# --- 1. força das chaves ---------------------------------------------------
@pytest.mark.parametrize(
    "fraca",
    [
        "curta",
        "chave-de-teste",
        "a" * 64,  # longa, mas sem entropia
        "troque esta chave por uma forte de verdade",  # frase/placeholder
        "changeme-changeme-changeme-changeme",
        "12345678901234567890123456789012",  # só dígitos sequenciais
    ],
)
def test_chave_fraca_recusada(fraca):
    assert chave_forte(fraca) is False


def test_chave_forte_aceita():
    assert chave_forte(secrets.token_urlsafe(32)) is True
    assert chave_forte(secrets.token_hex(32)) is True


def test_producao_com_chave_fraca_nao_sobe(monkeypatch):
    monkeypatch.setenv("CHUVAS_ENV", "production")
    monkeypatch.setenv("CHUVAS_API_KEY", "chave-de-teste")
    with pytest.raises(RuntimeError, match="fraca"):
        Config.do_ambiente()
    monkeypatch.setenv("CHUVAS_API_KEY", secrets.token_urlsafe(32))
    monkeypatch.setenv("CHUVAS_WEBHOOK_SECRET", "fraco")
    with pytest.raises(RuntimeError, match="CHUVAS_WEBHOOK_SECRET"):
        Config.do_ambiente()
    monkeypatch.delenv("CHUVAS_WEBHOOK_SECRET")
    assert Config.do_ambiente().producao is True


# --- 2/6. cache stale + fetch fora do lock ---------------------------------
class _Alerta:
    def __init__(self, id_):
        self.id = id_


def test_cache_stale_sinalizado_e_carimbo_nao_renova():
    relogio = [1000.0]
    cache = CacheAlertas([_Alerta("ex")], ttl=300, degradado_apos=1800,
                         backoff_falha=60, relogio=lambda: relogio[0])
    ok = cache.obter(lambda: [_Alerta("real-1")])
    assert (ok.fonte, ok.stale, ok.degradado, ok.idade_segundos) == ("inmet", False, False, 0)
    assert [a.id for a in ok.novos] == ["real-1"]

    def falha():
        raise RuntimeError("fonte fora")

    relogio[0] += 400  # passou do TTL; fonte falha
    stale = cache.obter(falha)
    assert stale.fonte == "inmet" and stale.stale is True and stale.degradado is False
    assert stale.idade_segundos == 400

    relogio[0] += 2000  # acima do teto: degradado, idade continua crescendo
    degradado = cache.obter(falha)
    assert degradado.stale is True and degradado.degradado is True
    assert degradado.idade_segundos == 2400  # carimbo NÃO renovou nas falhas


def test_cache_sem_dado_real_exemplo_degradado():
    cache = CacheAlertas([_Alerta("ex")])

    def falha():
        raise RuntimeError("fonte fora")

    r = cache.obter(falha)
    assert r.fonte == "exemplo" and r.degradado is True and r.idade_segundos is None


def test_fetch_fora_do_lock_quem_tem_dado_nao_espera():
    relogio = [0.0]
    cache = CacheAlertas([], ttl=10, backoff_falha=0, relogio=lambda: relogio[0])
    cache.obter(lambda: [_Alerta("real-1")])
    relogio[0] += 20  # vencido: próxima chamada vira líder e busca (lento)
    liberou = threading.Event()
    resultado_lider = []

    def busca_lenta():
        liberou.wait(5)
        return [_Alerta("real-2")]

    lider = threading.Thread(target=lambda: resultado_lider.append(cache.obter(busca_lenta)))
    lider.start()
    time.sleep(0.1)  # líder está dentro da busca
    inicio = time.monotonic()
    seguidor = cache.obter(lambda: [_Alerta("nunca")])
    assert time.monotonic() - inicio < 1  # não serializou atrás da fonte
    assert seguidor.stale is True and seguidor.alertas[0].id == "real-1"
    liberou.set()
    lider.join(5)
    assert resultado_lider[0].alertas[0].id == "real-2"
    assert [a.id for a in resultado_lider[0].novos] == ["real-2"]


# --- 3. despachante ---------------------------------------------------------
def test_despachante_entrega_com_hmac_e_retry():
    tentativas = []

    def transporte(url, corpo, headers):
        tentativas.append((url, corpo, dict(headers)))
        return 500 if len(tentativas) < 3 else 200

    desp = DespachanteWebhook(transporte=transporte, backoff_base=0.001,
                              dormir=lambda _s: None)
    segredo = secrets.token_urlsafe(32)
    assert desp.enfileirar_evento(
        url="https://exemplo.com/hook", segredo=segredo,
        evento_id="evt-1", dados={"evento": "alerta.novo"},
    )
    assert desp.aguardar(5)
    desp.parar()
    assert len(tentativas) == 3  # 500, 500, 200
    # id estável entre tentativas; assinatura válida em todas
    assert {h["X-Chuvas-Evento"] for _, _, h in tentativas} == {"evt-1"}
    for _, corpo, headers in tentativas:
        verificador = VerificadorWebhook(segredo)
        assert verificador.verificar(headers["X-Chuvas-Assinatura"], corpo, "evt-1")
    assert desp.contadores()["entregues"] == 1


def test_despachante_4xx_nao_repete_e_fila_cheia_descarta():
    chamadas = []
    desp = DespachanteWebhook(
        transporte=lambda u, c, h: chamadas.append(1) or 404,
        dormir=lambda _s: None,
    )
    desp.enfileirar_evento(url="https://exemplo.com/h", segredo="s" * 40,
                           evento_id="e1", dados={})
    assert desp.aguardar(5)
    desp.parar()
    assert len(chamadas) == 1
    assert desp.contadores()["falhas"] == 1

    bloqueado = threading.Event()
    desp2 = DespachanteWebhook(
        transporte=lambda u, c, h: bloqueado.wait(5) or 200, max_fila=1,
        dormir=lambda _s: None,
    )
    assert desp2.enfileirar_evento(url="https://exemplo.com/h", segredo="s" * 40,
                                   evento_id="a", dados={})
    time.sleep(0.1)  # worker pegou o 1º e está bloqueado no transporte
    assert desp2.enfileirar_evento(url="https://exemplo.com/h", segredo="s" * 40,
                                   evento_id="b", dados={})
    assert not desp2.enfileirar_evento(url="https://exemplo.com/h", segredo="s" * 40,
                                       evento_id="c", dados={})  # fila cheia
    bloqueado.set()
    assert desp2.aguardar(5)
    desp2.parar()
    assert desp2.contadores()["descartados"] == 1
