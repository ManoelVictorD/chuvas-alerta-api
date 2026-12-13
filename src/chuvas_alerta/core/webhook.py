"""Webhook de assinatura: validação anti-SSRF, assinatura HMAC e anti-replay.

- Destino: somente HTTPS, sem credenciais na URL, porta 443, host público.
  IPs privados/loopback/link-local/reservados são recusados — inclusive
  quando o nome resolve para um deles (proteção contra DNS rebinding na
  validação; quem entrega deve reconferir na conexão).
- Assinatura: HMAC-SHA256 sobre ``<timestamp>.<corpo>`` no header
  ``X-Chuvas-Assinatura: t=<unix>,v1=<hex>``.
- Replay: janela de 5 minutos no timestamp + registro de ids de evento
  já vistos (idempotência) no verificador.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import socket
import time
from collections import OrderedDict
from collections.abc import Callable
from urllib.parse import urlparse

from .consulta import EntradaInvalida

JANELA_REPLAY_SEGUNDOS = 300
_HOSTS_BLOQUEADOS = ("localhost",)
_SUFIXOS_BLOQUEADOS = (".local", ".internal", ".localhost", ".home", ".lan", ".corp")


def _ip_publico(ip: str) -> bool:
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (
        endereco.is_private
        or endereco.is_loopback
        or endereco.is_link_local
        or endereco.is_multicast
        or endereco.is_reserved
        or endereco.is_unspecified
    )


def validar_url_webhook(url: str, resolver: Callable[[str], list[str]] | None = None) -> str:
    """Valida a URL de destino e devolve a URL normalizada. Levanta EntradaInvalida."""
    if not isinstance(url, str) or not (10 <= len(url) <= 500):
        raise EntradaInvalida("URL do webhook inválida.")
    try:
        partes = urlparse(url.strip())
        porta = partes.port
    except ValueError:
        raise EntradaInvalida("URL do webhook inválida.") from None
    if partes.scheme != "https":
        raise EntradaInvalida("URL do webhook precisa ser HTTPS.")
    if partes.username or partes.password:
        raise EntradaInvalida("URL do webhook não pode conter credenciais.")
    host = (partes.hostname or "").lower()
    if not host or host in _HOSTS_BLOQUEADOS or host.endswith(_SUFIXOS_BLOQUEADOS):
        raise EntradaInvalida("URL do webhook aponta para host não público.")
    if porta not in (None, 443):
        raise EntradaInvalida("URL do webhook só pode usar a porta 443.")
    if partes.fragment:
        raise EntradaInvalida("URL do webhook não pode conter fragmento (#).")

    # Host literal (IP): confere direto. Nome: resolve e confere TODOS os IPs.
    try:
        ipaddress.ip_address(host)
        ips = [host]
    except ValueError:
        ips = (resolver or _resolver_padrao)(host)
        if not ips:
            raise EntradaInvalida("Não foi possível resolver o host do webhook.") from None
    if not all(_ip_publico(ip) for ip in ips):
        raise EntradaInvalida("URL do webhook resolve para endereço não público (SSRF).")
    return url.strip()


def _resolver_padrao(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError):
        return []
    return sorted({str(info[4][0]) for info in infos})


def assinar(segredo: str, corpo: bytes, timestamp: int | None = None) -> str:
    """Header de assinatura para o corpo exato que será enviado."""
    ts = int(time.time()) if timestamp is None else timestamp
    mac = hmac.new(segredo.encode("utf-8"), f"{ts}.".encode() + corpo, hashlib.sha256).hexdigest()
    return f"t={ts},v1={mac}"


class VerificadorWebhook:
    """Verifica assinatura, janela de tempo e replay de id de evento."""

    def __init__(self, segredo: str, capacidade: int = 10000) -> None:
        self._segredo = segredo
        self._vistos: OrderedDict[str, None] = OrderedDict()
        self._capacidade = capacidade

    def verificar(
        self, header: str, corpo: bytes, evento_id: str, agora: int | None = None
    ) -> bool:
        momento = int(time.time()) if agora is None else agora
        partes = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
        try:
            ts = int(partes["t"])
        except (KeyError, ValueError):
            return False
        if abs(momento - ts) > JANELA_REPLAY_SEGUNDOS:
            return False
        esperado = assinar(self._segredo, corpo, ts).split("v1=", 1)[1]
        if not hmac.compare_digest(partes.get("v1", ""), esperado):
            return False
        if evento_id in self._vistos:
            return False  # replay: mesmo evento entregue de novo
        self._vistos[evento_id] = None
        while len(self._vistos) > self._capacidade:
            self._vistos.popitem(last=False)
        return True
