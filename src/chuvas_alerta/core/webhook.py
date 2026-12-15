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

import base64
import hashlib
import hmac
import ipaddress
import re
import secrets
import socket
import time
from collections import OrderedDict
from collections.abc import Callable
from urllib.parse import urlparse, urlunparse

from .consulta import EntradaInvalida

JANELA_REPLAY_SEGUNDOS = 300
_HOSTS_BLOQUEADOS = ("localhost",)
_SUFIXOS_BLOQUEADOS = (".local", ".internal", ".localhost", ".home", ".lan", ".corp")
# Redes especiais que is_global libera mas não são destino público comum.
_REDES_BLOQUEADAS = (
    ipaddress.ip_network("192.0.0.0/24"),  # IETF Protocol Assignments
    ipaddress.ip_network("192.88.99.0/24"),  # 6to4 relay (deprecado)
)
_CONTROLE_PERCENT = re.compile(r"%(0[0-9a-f]|1[0-9a-f]|7f)", re.IGNORECASE)


def _ip_publico(ip: str) -> bool:
    """Só endereço globalmente roteável (B3: is_global cobre CGNAT
    100.64.0.0/10, que is_private NÃO cobre). Formas que embutem IPv4
    (mapped, NAT64 64:ff9b::/96, 6to4, Teredo) são desembrulhadas e o
    IPv4 embutido precisa ser público também."""
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if isinstance(endereco, ipaddress.IPv6Address):
        embutido = endereco.ipv4_mapped or endereco.sixtofour or endereco.teredo
        if embutido is not None:
            return _ip_publico(str(embutido))
        if endereco in ipaddress.ip_network("64:ff9b::/96"):
            return _ip_publico(str(ipaddress.IPv4Address(int(endereco) & 0xFFFFFFFF)))
    if any(endereco in rede for rede in _REDES_BLOQUEADAS if endereco.version == rede.version):
        return False
    return bool(
        endereco.is_global
        and not endereco.is_private
        and not endereco.is_loopback
        and not endereco.is_link_local
        and not endereco.is_multicast
        and not endereco.is_reserved
        and not endereco.is_unspecified
    )


def validar_url_webhook(url: str, resolver: Callable[[str], list[str]] | None = None) -> str:
    """Valida a URL de destino e devolve a URL normalizada. Levanta EntradaInvalida."""
    if not isinstance(url, str) or not (10 <= len(url) <= 500):
        raise EntradaInvalida("URL do webhook inválida.")
    limpa = url.strip()
    # Controles (crus ou percent-encoded, ex.: %0d%0a), espaço e barra
    # invertida fazem despachantes interpretarem a URL de outro jeito.
    if (
        any(ord(c) < 0x21 or ord(c) == 0x7F for c in limpa)
        or "\\" in limpa
        or _CONTROLE_PERCENT.search(limpa)
    ):
        raise EntradaInvalida("URL do webhook inválida.")
    try:
        partes = urlparse(limpa)
        porta = partes.port
    except ValueError:
        raise EntradaInvalida("URL do webhook inválida.") from None
    if partes.scheme.lower() != "https":
        raise EntradaInvalida("URL do webhook precisa ser HTTPS.")
    if partes.username or partes.password:
        raise EntradaInvalida("URL do webhook não pode conter credenciais.")
    host = (partes.hostname or "").lower().rstrip(".")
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
    # Normalizada: scheme/host minúsculos, sem ponto final, sem :443 explícito.
    netloc = f"[{host}]" if ":" in host else host
    return urlunparse(("https", netloc, partes.path or "/", "", partes.query, ""))


def _resolver_padrao(host: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError):
        return []
    return sorted({str(info[4][0]) for info in infos})


def _fluxo(chave: bytes, nonce: bytes, tamanho: int) -> bytes:
    """Keystream HMAC-SHA256 em modo contador (cifra de fluxo autenticada
    abaixo com encrypt-then-MAC; sem dependência externa)."""
    saida = b""
    contador = 0
    while len(saida) < tamanho:
        saida += hmac.new(chave, nonce + contador.to_bytes(4, "big"), hashlib.sha256).digest()
        contador += 1
    return saida[:tamanho]


def cifrar_segredo(chave_servidor: bytes, segredo: str) -> str:
    """Guarda o segredo da assinatura cifrado (B1): o servidor precisa dele
    para assinar entregas, mas ele nunca fica em claro no armazenamento.
    Formato: base64url(nonce || ciphertext || HMAC(nonce||ciphertext))."""
    claro = segredo.encode("utf-8")
    nonce = secrets.token_bytes(16)
    cifrado = bytes(
        a ^ b for a, b in zip(claro, _fluxo(chave_servidor, nonce, len(claro)), strict=True)
    )
    tag = hmac.new(chave_servidor, b"tag:" + nonce + cifrado, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(nonce + cifrado + tag).decode("ascii")


def decifrar_segredo(chave_servidor: bytes, guardado: str) -> str | None:
    """Inverso de cifrar_segredo; None se adulterado/chave errada."""
    try:
        bruto = base64.urlsafe_b64decode(guardado.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return None
    if len(bruto) < 16 + 32:
        return None
    nonce, cifrado, tag = bruto[:16], bruto[16:-32], bruto[-32:]
    esperado = hmac.new(chave_servidor, b"tag:" + nonce + cifrado, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, esperado):
        return None
    claro = bytes(
        a ^ b for a, b in zip(cifrado, _fluxo(chave_servidor, nonce, len(cifrado)), strict=True)
    )
    try:
        return claro.decode("utf-8")
    except UnicodeDecodeError:
        return None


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
        if not hmac.compare_digest(partes.get("v1", "").encode(), esperado.encode()):
            return False
        if evento_id in self._vistos:
            return False  # replay: mesmo evento entregue de novo
        self._vistos[evento_id] = None
        while len(self._vistos) > self._capacidade:
            self._vistos.popitem(last=False)
        return True
