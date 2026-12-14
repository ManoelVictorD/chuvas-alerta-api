"""Despachante de entrega do webhook (auditoria 14/12, importante 3).

Antes a API só criava a assinatura e montava o payload de teste — a
entrega HTTP ficava para um "despachante do hospedeiro" que não existia.
Agora entrega de verdade, na mesma arquitetura em memória:

- Fila limitada (``queue.Queue`` com teto): fila cheia recusa e conta a
  perda, nunca cresce sem limite nem bloqueia quem enfileira.
- Um worker (thread daemon, sobe preguiçosamente no 1º evento).
- Retry com backoff exponencial + jitter, teto de tentativas; 4xx (exceto
  408/429) não repete — destino recusou, repetir não ajuda.
- Cada tentativa é assinada de novo (timestamp fresco, janela anti-replay
  de 5 min) com o segredo DA assinatura; o ``X-Chuvas-Evento`` é estável
  entre tentativas para o receptor deduplicar.
- Anti-SSRF na entrega: a URL é revalidada (DNS incluído) a cada tentativa
  e a conexão é fixada num IP já validado como público, com SNI e
  verificação de certificado para o host original — fecha a janela de
  DNS rebinding entre validar e conectar. Sem redirect (3xx = falha).
- Timeout curto, resposta lida com teto e descartada.

Limite honesto (documentado no README): fila em memória — restart perde
eventos enfileirados, igual às assinaturas. Persistência é o próximo passo
do roadmap, sem mudar este contrato.
"""

from __future__ import annotations

import http.client
import json
import logging
import queue
import random
import socket
import ssl
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from .consulta import EntradaInvalida
from .webhook import _ip_publico, _resolver_padrao, assinar, validar_url_webhook

log = logging.getLogger("chuvas_alerta.despachante")

MAX_FILA = 1000
MAX_TENTATIVAS = 5
BACKOFF_BASE_SEGUNDOS = 1.0
BACKOFF_TETO_SEGUNDOS = 60.0
TIMEOUT_SEGUNDOS = 5.0
MAX_RESPOSTA_BYTES = 64 * 1024

# Transporte injetável (testes): (url, corpo, headers) -> status HTTP.
Transporte = Callable[[str, bytes, dict[str, str]], int]


@dataclass(frozen=True)
class EventoWebhook:
    url: str
    segredo: str
    evento_id: str
    corpo: bytes


def _transporte_https_fixado(url: str, corpo: bytes, headers: dict[str, str]) -> int:
    """POST HTTPS com IP fixado no endereço validado (anti-rebinding)."""
    # Revalida tudo (inclusive DNS) no momento da entrega.
    url_validada = validar_url_webhook(url)
    partes = urlparse(url_validada)
    host = partes.hostname or ""
    caminho = partes.path or "/"
    if partes.query:
        caminho = f"{caminho}?{partes.query}"
    try:
        import ipaddress

        ipaddress.ip_address(host)
        ips = [host]
    except ValueError:
        ips = _resolver_padrao(host)
    ips_publicos = [ip for ip in ips if _ip_publico(ip)]
    if not ips_publicos:
        raise EntradaInvalida("URL do webhook resolve para endereço não público (SSRF).")
    ultimo_erro: Exception | None = None
    # Contexto verificador explícito: create_default_context() exige
    # certificado válido (CERT_REQUIRED) e confere o hostname
    # (check_hostname=True) — provado aqui, não presumido. É o que torna
    # o HTTPSConnection abaixo seguro: a regra do Semgrep mira o uso
    # histórico sem verificação (pré-PEP 476); aqui a verificação é
    # obrigatória e o socket é fixado no IP público já validado
    # (anti-SSRF/rebinding), com SNI e certificado para o host original.
    contexto = ssl.create_default_context()
    contexto.minimum_version = ssl.TLSVersion.TLSv1_2
    if contexto.verify_mode != ssl.CERT_REQUIRED or not contexto.check_hostname:
        raise EntradaInvalida("contexto TLS sem verificação de certificado/hostname.")
    for ip in ips_publicos:
        conexao = http.client.HTTPSConnection(  # noqa: E501 # nosemgrep: python.lang.security.audit.httpsconnection-detected.httpsconnection-detected -- contexto verificador provado acima, socket fixado no IP validado
            host, 443, timeout=TIMEOUT_SEGUNDOS, context=contexto
        )
        try:
            # Conecta no IP validado, mas TLS/SNI/certificado para o host.
            bruto = socket.create_connection((ip, 443), timeout=TIMEOUT_SEGUNDOS)
            conexao.sock = contexto.wrap_socket(bruto, server_hostname=host)
            conexao.request("POST", caminho, body=corpo, headers=headers)
            resposta = conexao.getresponse()
            resposta.read(MAX_RESPOSTA_BYTES + 1)  # teto; corpo descartado
            return int(resposta.status)
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            ultimo_erro = exc
        finally:
            conexao.close()
    raise ConnectionError(f"entrega falhou: {type(ultimo_erro).__name__}")


class DespachanteWebhook:
    """Fila + worker + retry. ``enfileirar`` nunca bloqueia nem levanta."""

    def __init__(
        self,
        *,
        transporte: Transporte | None = None,
        max_fila: int = MAX_FILA,
        max_tentativas: int = MAX_TENTATIVAS,
        backoff_base: float = BACKOFF_BASE_SEGUNDOS,
        dormir: Callable[[float], None] = time.sleep,
    ) -> None:
        self._transporte = transporte or _transporte_https_fixado
        self._fila: queue.Queue[EventoWebhook | None] = queue.Queue(maxsize=max_fila)
        self._max_tentativas = max_tentativas
        self._backoff_base = backoff_base
        self._dormir = dormir
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None
        self._contadores = {"enfileirados": 0, "entregues": 0, "falhas": 0, "descartados": 0}

    def _garantir_worker(self) -> None:
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(
                    target=self._rodar, name="chuvas-webhook-despachante", daemon=True
                )
                self._worker.start()

    def enfileirar(self, evento: EventoWebhook) -> bool:
        """True se entrou na fila; False se cheia (perda contada/logada)."""
        self._garantir_worker()
        try:
            self._fila.put_nowait(evento)
        except queue.Full:
            with self._lock:
                self._contadores["descartados"] += 1
            log.warning("webhook_descartado fila_cheia evento=%s", evento.evento_id[:16])
            return False
        with self._lock:
            self._contadores["enfileirados"] += 1
        return True

    def enfileirar_evento(
        self, *, url: str, segredo: str, evento_id: str, dados: dict[str, Any]
    ) -> bool:
        corpo = json.dumps(dados, ensure_ascii=False, separators=(",", ":")).encode()
        return self.enfileirar(
            EventoWebhook(url=url, segredo=segredo, evento_id=evento_id, corpo=corpo)
        )

    def _rodar(self) -> None:
        while True:
            evento = self._fila.get()
            try:
                if evento is None:  # sinal de parada (testes/shutdown)
                    return
                self._entregar(evento)
            finally:
                self._fila.task_done()

    def _entregar(self, evento: EventoWebhook) -> None:
        for tentativa in range(1, self._max_tentativas + 1):
            headers = {
                "Content-Type": "application/json",
                "User-Agent": "chuvas-alerta-api/webhook",
                # Assinatura fresca por tentativa (janela anti-replay);
                # id do evento estável para o receptor deduplicar.
                "X-Chuvas-Assinatura": assinar(evento.segredo, evento.corpo),
                "X-Chuvas-Evento": evento.evento_id,
            }
            try:
                status = self._transporte(evento.url, evento.corpo, headers)
            except Exception as exc:  # noqa: BLE001 - rede/SSRF: retry com teto
                status = 0
                log.warning(
                    "webhook_falha evento=%s tentativa=%d erro=%s",
                    evento.evento_id[:16],
                    tentativa,
                    type(exc).__name__,
                )
            if 200 <= status < 300:
                with self._lock:
                    self._contadores["entregues"] += 1
                log.info(
                    "webhook_entregue evento=%s tentativa=%d status=%d",
                    evento.evento_id[:16],
                    tentativa,
                    status,
                )
                return
            # 4xx definitivo (exceto timeout/rate-limit): não repete.
            if 400 <= status < 500 and status not in (408, 429):
                break
            if tentativa < self._max_tentativas:
                espera = min(BACKOFF_TETO_SEGUNDOS, self._backoff_base * (2 ** (tentativa - 1)))
                self._dormir(espera + random.uniform(0, espera * 0.25))  # noqa: S311 - jitter
        with self._lock:
            self._contadores["falhas"] += 1
        log.warning("webhook_falha_definitiva evento=%s", evento.evento_id[:16])

    def aguardar(self, timeout: float = 10.0) -> bool:
        """Espera a fila esvaziar (testes/shutdown gracioso)."""
        limite = time.monotonic() + timeout
        while time.monotonic() < limite:
            if self._fila.unfinished_tasks == 0:
                return True
            time.sleep(0.01)
        return self._fila.unfinished_tasks == 0

    def parar(self) -> None:
        with self._lock:
            worker = self._worker
            self._worker = None
        if worker is not None and worker.is_alive():
            self._fila.put(None)
            worker.join(timeout=5)

    def contadores(self) -> dict[str, int]:
        with self._lock:
            return dict(self._contadores)
