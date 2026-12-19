"""API HTTP do chuvas-alerta-api (FastAPI, OpenAPI em /openapi.json).

Honestidade de dados: sem fonte real acessível, toda resposta usa o dataset
de exemplo e diz isso em ``fonte``/``dados_de_exemplo``/``aviso``. Alerta de
exemplo nunca é apresentado como real.

Proteções (auditoria quíntupla 13/12): middleware ASGI puro mais externo —
teto de corpo contando o stream (chunked incluído, B4), rate limit com
memória limitada, headers de segurança em TODA resposta (inclusive
413/429/500), CORS só leitura, escrita de webhook fail-closed (B5) e
segredo por assinatura guardado cifrado e usado de verdade na assinatura
do teste (B1). /docs é página local sem CDN (B6), desligada fora de dev
por padrão.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import secrets
import time
from collections import OrderedDict, deque
from datetime import datetime, timezone
from threading import Lock
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request, Security
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from . import __version__
from .config import Config
from .core.cache import CacheAlertas, ResultadoCache
from .core.consulta import (
    EntradaInvalida,
    buscar_municipios,
    filtrar,
    historico,
    municipio_por_cep,
    normalizar_cep,
    normalizar_uf,
)
from .core.dados import (
    ALERTAS_EXEMPLO,
    MUNICIPIOS,
    PESO_SEVERIDADE,
    ROTULO_SEVERIDADE,
    UF_CODIGO_IBGE,
    VERSAO_DATASET,
)
from .core.despachante import DespachanteWebhook
from .core.fonte_inmet import buscar_alertas_reais
from .core.webhook import assinar, cifrar_segredo, decifrar_segredo, validar_url_webhook

log = logging.getLogger("chuvas_alerta")

AVISO_EXEMPLO = (
    "Dados de EXEMPLO (fictícios) para demonstrar o formato da API — não são "
    "alertas reais. Para alertas oficiais: INMET (avisos.inmet.gov.br) e "
    "Defesa Civil (SMS com seu CEP para 40199; emergência 199)."
)
COBERTURA = (
    "CEP e busca por nome cobrem os 10 municípios do dataset de exemplo; "
    "o filtro por UF cobre qualquer município da fonte real (prefixo IBGE)."
)
TTL_ASSINATURA_DIAS = 30
MAX_ASSINATURAS_POR_DONO = 50

_CHAVE_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)


class PedidoAssinatura(BaseModel):
    url: str = Field(min_length=10, max_length=500)
    cep: str | None = Field(default=None, max_length=20)
    uf: str | None = Field(default=None, max_length=2)
    severidade_minima: str = Field(default="perigo_potencial", max_length=30)


class RateLimit:
    """Janela deslizante por chave, com memória limitada (importante 3):
    chaves expiradas são removidas e há teto de chaves (LRU). Atrás de
    proxy todos dividem o IP do proxy (X-Forwarded-For é ignorado de
    propósito, contra spoof) — documentado no README."""

    def __init__(self, por_minuto: int, max_chaves: int = 10_000) -> None:
        self.limite = por_minuto
        self.max_chaves = max_chaves
        self._janelas: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()
        self._chamadas = 0

    def _limpar(self, agora: float) -> None:
        vazias = [
            chave
            for chave, janela in self._janelas.items()
            if not janela or agora - janela[-1] > 60
        ]
        for chave in vazias:
            del self._janelas[chave]
        while len(self._janelas) >= self.max_chaves:
            self._janelas.popitem(last=False)

    def permitir(self, chave: str) -> bool:
        agora = time.monotonic()
        with self._lock:
            self._chamadas += 1
            if self._chamadas % 1000 == 0 or len(self._janelas) >= self.max_chaves:
                self._limpar(agora)
            janela = self._janelas.get(chave)
            if janela is None:
                janela = self._janelas[chave] = deque()
            else:
                self._janelas.move_to_end(chave)
            while janela and agora - janela[0] > 60:
                janela.popleft()
            if len(janela) >= self.limite:
                return False
            janela.append(agora)
            return True

    def total_chaves(self) -> int:
        with self._lock:
            return len(self._janelas)


class Assinaturas:
    """Assinaturas de webhook em memória, com dono, TTL e quota
    (importante 4). Restart perde tudo — documentado; troque por banco
    mantendo as mesmas validações."""

    def __init__(self, capacidade: int = 1000, ttl_segundos: float = TTL_ASSINATURA_DIAS * 86400):
        self._itens: dict[str, dict[str, Any]] = {}
        self._capacidade = capacidade
        self._ttl = ttl_segundos
        self._lock = Lock()

    def _expirar(self, agora: float) -> None:
        vencidas = [i for i, item in self._itens.items() if item["expira_em_ts"] <= agora]
        for i in vencidas:
            del self._itens[i]

    def criar(self, dados: dict[str, Any]) -> dict[str, Any]:
        agora = time.time()
        with self._lock:
            self._expirar(agora)
            do_dono = sum(1 for i in self._itens.values() if i["dono"] == dados["dono"])
            if do_dono >= MAX_ASSINATURAS_POR_DONO:
                raise HTTPException(
                    status_code=429, detail="limite de assinaturas por chave atingido"
                )
            if len(self._itens) >= self._capacidade:
                raise HTTPException(status_code=429, detail="limite de assinaturas atingido")
            item = {
                "id": secrets.token_hex(16),
                "criada_em_ts": agora,
                "expira_em_ts": agora + self._ttl,
                **dados,
            }
            self._itens[item["id"]] = item
            return item

    def obter(self, assinatura_id: str, dono: str) -> dict[str, Any] | None:
        with self._lock:
            self._expirar(time.time())
            item = self._itens.get(assinatura_id)
            if item is None or not hmac.compare_digest(item["dono"], dono):
                return None  # de outro dono = não existe (não vaza existência)
            return item

    def listar(self) -> list[dict[str, Any]]:
        """Instantâneo das assinaturas vivas (para o despachante)."""
        with self._lock:
            self._expirar(time.time())
            return list(self._itens.values())

    def remover(self, assinatura_id: str, dono: str) -> bool:
        with self._lock:
            self._expirar(time.time())
            item = self._itens.get(assinatura_id)
            if item is None or not hmac.compare_digest(item["dono"], dono):
                return False
            del self._itens[assinatura_id]
            return True


def _headers_seguranca(path: str) -> dict[str, str]:
    if path.startswith("/docs"):
        csp = (
            "default-src 'none'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'"
        )
    else:
        csp = "default-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    return {
        "x-content-type-options": "nosniff",
        "x-frame-options": "DENY",
        "referrer-policy": "no-referrer",
        "cache-control": "no-store",
        "content-security-policy": csp,
        "strict-transport-security": "max-age=31536000; includeSubDomains",
        "permissions-policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
        "cross-origin-opener-policy": "same-origin",
        "cross-origin-embedder-policy": "require-corp",
        "cross-origin-resource-policy": "cross-origin",
    }


class ProtecoesASGI:
    """Middleware ASGI puro, o mais externo: garante headers e teto de
    corpo em qualquer caminho, inclusive erro 500 (importante 1, B4)."""

    def __init__(
        self, app: Any, cfg: Config, limite: RateLimit, metricas: dict | None = None
    ) -> None:
        self.app = app
        self.cfg = cfg
        self.limite = limite
        self.metricas = metricas if metricas is not None else {"requisicoes": 0, "erros5xx": 0}

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        method = scope.get("method", "GET")
        headers_req = {
            k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])
        }
        origem = headers_req.get("origin")
        # Observabilidade (ESP-05/20): request-id propagado/gerado, sem PII.
        rid_bruto = headers_req.get("x-request-id", "")
        rid_valido = rid_bruto.replace("-", "").isalnum() and len(rid_bruto) <= 64
        request_id = rid_bruto if rid_valido else secrets.token_hex(8)
        self.metricas["requisicoes"] += 1

        async def responder(status: int, corpo: bytes, extras: dict[str, str]) -> None:
            cabecalhos = {**_headers_seguranca(path), "x-request-id": request_id, **extras}
            if origem and method in ("GET", "HEAD", "OPTIONS"):
                cabecalhos["access-control-allow-origin"] = "*"
            await send(
                {
                    "type": "http.response.start",
                    "status": status,
                    "headers": [(k.encode(), v.encode()) for k, v in cabecalhos.items()]
                    + [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": corpo})

        # CORS só leitura (importante 7): preflight de GET/HEAD liberado
        # para qualquer origem, sem credenciais; escrita não tem CORS.
        if method == "OPTIONS" and origem:
            pedido = headers_req.get("access-control-request-method", "").upper()
            if pedido in ("GET", "HEAD"):
                await responder(
                    204,
                    b"",
                    {
                        "access-control-allow-methods": "GET, HEAD, OPTIONS",
                        "access-control-allow-headers": "content-type",
                        "access-control-max-age": "86400",
                    },
                )
                return

        if path.startswith("/v1/"):
            cliente = (scope.get("client") or ("desconhecido",))[0]
            if not self.limite.permitir(str(cliente)):
                await responder(
                    429,
                    b'{"detail":"muitas consultas; aguarde um minuto"}',
                    {"retry-after": "60"},
                )
                return

        # Teto de corpo contando o stream (B4): vale com ou sem
        # Content-Length, inclusive chunked. Buffer limitado ao teto+1.
        corpo = b""
        if method in ("POST", "PUT", "PATCH"):
            while True:
                mensagem = await receive()
                if mensagem["type"] == "http.disconnect":
                    return
                corpo += mensagem.get("body", b"")
                if len(corpo) > self.cfg.max_body_bytes:
                    await responder(413, b'{"detail":"corpo grande demais"}', {})
                    return
                if not mensagem.get("more_body"):
                    break
            entregue = False

            async def receive_corpo() -> dict:
                nonlocal entregue
                if entregue:
                    return {"type": "http.disconnect"}
                entregue = True
                return {"type": "http.request", "body": corpo, "more_body": False}

            receive = receive_corpo

        async def send_com_headers(mensagem: dict) -> None:
            if mensagem["type"] == "http.response.start":
                existentes = {k.decode("latin-1").lower() for k, _ in mensagem.get("headers", [])}
                novos = [
                    (k.encode(), v.encode())
                    for k, v in _headers_seguranca(path).items()
                    if k not in existentes
                ]
                if origem and method in ("GET", "HEAD"):
                    novos.append((b"access-control-allow-origin", b"*"))
                if "x-request-id" not in existentes:
                    novos.append((b"x-request-id", request_id.encode()))
                if mensagem.get("status", 200) >= 500:
                    self.metricas["erros5xx"] += 1
                mensagem = {**mensagem, "headers": list(mensagem.get("headers", [])) + novos}
            await send(mensagem)

        try:
            await self.app(scope, receive, send_com_headers)
        except Exception:  # noqa: BLE001 - último anteparo: 500 genérico com headers
            log.exception("erro interno não tratado")
            try:
                await responder(500, b'{"detail":"erro interno; tente de novo"}', {})
            except Exception:  # noqa: BLE001, S110 - resposta já começou
                pass


_DOCS_HTML = """<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>chuvas-alerta-api — documentação</title>
<link rel="stylesheet" href="/docs/style.css"></head>
<body><h1>chuvas-alerta-api</h1>
<p>Documentação local (sem CDN). Especificação completa em
<a href="/openapi.json">/openapi.json</a>. Escrita de webhook exige o
header <code>X-API-Key</code>.</p>
<ul id="rotas"></ul>
<script src="/docs/app.js"></script></body></html>
"""

_DOCS_JS = """"use strict";
fetch("/openapi.json").then(function (r) { return r.json(); }).then(function (spec) {
  var lista = document.getElementById("rotas");
  Object.keys(spec.paths).sort().forEach(function (caminho) {
    Object.keys(spec.paths[caminho]).forEach(function (metodo) {
      var item = document.createElement("li");
      var op = spec.paths[caminho][metodo];
      item.textContent = metodo.toUpperCase() + " " + caminho +
        (op.summary ? " — " + op.summary : "");
      lista.appendChild(item);
    });
  });
}).catch(function () {
  document.getElementById("rotas").textContent = "Falha ao carregar /openapi.json.";
});
"""

_DOCS_CSS = (
    "body{font-family:system-ui,sans-serif;margin:2rem;background:#23272e;color:#e5e7eb}"
    "a{color:#38bdf8}code{color:#fca5a5}li{margin:.3rem 0}"
)


def create_app(config: Config | None = None) -> FastAPI:
    cfg = config or Config.do_ambiente()
    app = FastAPI(
        title="chuvas-alerta-api",
        version=__version__,
        description=(
            "Alertas de chuva (INMET + Defesa Civil) por CEP, município e UF, "
            "com severidade, vigência, histórico e webhook assinado (HMAC). "
            "Sem fonte real acessível, responde com dataset de exemplo rotulado. "
            "Leitura pública (CORS aberto, sem credenciais); escrita de webhook "
            "exige X-API-Key."
        ),
        docs_url=None,
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    limite = RateLimit(cfg.rate_limit_por_minuto)
    assinaturas = Assinaturas()
    app.state.assinaturas = assinaturas
    app.state.rate_limit = limite
    # Chave de cifra dos segredos em repouso (B1). Sem segredo de servidor
    # configurado, chave efêmera por processo: as assinaturas também são
    # em memória, então nada sobrevive ao restart de qualquer forma.
    material = cfg.webhook_secret or cfg.api_key
    chave_cifra = (
        hashlib.scrypt(material.encode(), salt=b"chuvas-alerta-api/v1", n=2**14, r=8, p=1, dklen=32)
        if material
        else secrets.token_bytes(32)
    )
    cache = CacheAlertas(list(ALERTAS_EXEMPLO))
    despachante = DespachanteWebhook()
    despacho_ativo = cfg.webhook_despacho if cfg.webhook_despacho is not None else not cfg.dev
    app.state.despachante = despachante
    app.state.cache_alertas = cache

    def _disparar_webhooks(novos: list) -> None:
        """Alerta real novo -> evento enfileirado para cada assinatura que
        casa (UF por prefixo IBGE ou município do CEP, severidade mínima).
        Teto por assinatura por busca; fila cheia conta perda no despachante."""
        if not despacho_ativo or not novos:
            return
        for assinatura in assinaturas.listar():
            segredo = decifrar_segredo(chave_cifra, assinatura["segredo_cifrado"])
            if segredo is None:
                continue
            prefixo = UF_CODIGO_IBGE.get(assinatura["uf"] or "")
            mun = municipio_por_cep(assinatura["cep"]) if assinatura["cep"] else None
            enviados = 0
            for alerta in novos:
                if enviados >= 20:
                    break
                if PESO_SEVERIDADE.get(alerta.severidade, 0) < PESO_SEVERIDADE.get(
                    assinatura["severidade_minima"], 1
                ):
                    continue
                casa_uf = prefixo is not None and any(
                    codigo.startswith(prefixo) for codigo in alerta.municipios
                )
                casa_cep = mun is not None and mun.codigo_ibge in alerta.municipios
                if not (casa_uf or casa_cep):
                    continue
                evento_id = secrets.token_hex(16)
                despachante.enfileirar_evento(
                    url=assinatura["url"],
                    segredo=segredo,
                    evento_id=evento_id,
                    dados={
                        "evento": "alerta.novo",
                        "id": evento_id,
                        "assinatura_id": assinatura["id"],
                        "dados_de_exemplo": False,
                        "alerta": alerta.para_dict("vigente"),
                    },
                )
                enviados += 1

    def obter_alertas() -> ResultadoCache:
        """Cache com idade/stale/degradado (14/12): busca fora do lock,
        dado velho sinalizado, carimbo nunca renovado em falha."""
        if not cfg.usar_fonte_real:
            return ResultadoCache(
                alertas=list(ALERTAS_EXEMPLO),
                fonte="exemplo",
                idade_segundos=None,
                stale=False,
                degradado=False,
            )
        resultado = cache.obter(lambda: buscar_alertas_reais(cfg.fonte_url))
        if resultado.novos:
            _disparar_webhooks(resultado.novos)
        return resultado

    def envelope(resultado: ResultadoCache, alertas: list[dict], **extra: Any) -> dict[str, Any]:
        corpo: dict[str, Any] = {
            "fonte": resultado.fonte,
            "dados_de_exemplo": resultado.fonte == "exemplo",
            # Idade/stale/degradado sempre presentes (14/12, importante 2):
            # dado real velho nunca se apresenta como fresco.
            "idade_segundos": resultado.idade_segundos,
            "stale": resultado.stale,
            "degradado": resultado.degradado,
            "quantidade": len(alertas),
            "alertas": alertas,
            "cobertura": COBERTURA,
            **extra,
        }
        if resultado.fonte == "exemplo":
            corpo["aviso"] = AVISO_EXEMPLO
            corpo["dataset"] = VERSAO_DATASET
            if resultado.degradado:
                corpo["aviso_fonte"] = (
                    "Fonte real indisponível nesta instância agora; "
                    "mostrando o exemplo rotulado, nunca dado real velho "
                    "como se fosse atual."
                )
        elif resultado.stale:
            corpo["aviso_fonte"] = (
                f"Fonte real sem atualização há {resultado.idade_segundos}s; "
                "dado em cache sinalizado como stale"
                + (" e degradado (acima do teto de idade)." if resultado.degradado else ".")
            )
        return corpo

    def exigir_escrita(request: Request, x_api_key: str | None) -> str:
        """Fail-closed (B5). Devolve o dono (hash da chave ou do IP em dev)."""
        cliente = request.client.host if request.client else ""
        if cfg.api_key:
            if not hmac.compare_digest((x_api_key or "").encode(), cfg.api_key.encode()):
                log.warning("auth_falha ip=%s rota=%s", cliente, request.url.path)
                raise HTTPException(status_code=401, detail="chave de API inválida ou ausente")
            return hashlib.scrypt(
                cfg.api_key.encode(), salt=b"chuvas-dono/v1", n=2**14, r=8, p=1, dklen=32
            ).hex()
        # Sem chave: só dev explícito + loopback (o CLI local escuta em
        # 127.0.0.1). Qualquer outro caso: escrita desligada.
        try:
            loopback = ipaddress.ip_address(cliente).is_loopback
        except ValueError:
            loopback = False
        if cfg.dev and loopback:
            return hashlib.sha256(f"dev:{cliente}".encode()).hexdigest()
        log.warning("escrita_desligada ip=%s rota=%s", cliente, request.url.path)
        raise HTTPException(
            status_code=503,
            detail="escrita de webhook desligada: configure CHUVAS_API_KEY",
        )

    @app.exception_handler(EntradaInvalida)
    async def entrada_invalida(request: Request, exc: EntradaInvalida) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(RequestValidationError)
    async def validacao(request: Request, exc: RequestValidationError) -> JSONResponse:
        # Erro sem eco do input (melhoria): só campo e mensagem.
        erros = [
            {"campo": ".".join(str(p) for p in e.get("loc", [])), "mensagem": e.get("msg", "")}
            for e in exc.errors()
        ]
        return JSONResponse({"detail": "entrada inválida", "erros": erros}, status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_erro(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return JSONResponse({"detail": str(exc.detail)}, status_code=exc.status_code)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "versao": __version__}

    @app.get("/metrics")
    def metrics() -> dict[str, int]:
        return dict(app.state.metricas)

    @app.get("/")
    def raiz() -> dict[str, Any]:
        endpoints = [
            "GET /v1/alertas?uf=MG&severidade_minima=perigo",
            "GET /v1/alertas/cep/{cep}",
            "GET /v1/alertas/municipio/{nome}?uf=MG",
            "GET /v1/historico",
            "GET /v1/municipios",
            "GET /v1/severidades",
            "POST /v1/webhooks/assinaturas",
            "DELETE /v1/webhooks/assinaturas/{id}",
            "POST /v1/webhooks/teste/{id}",
            "GET /openapi.json",
            "GET /health",
        ]
        if cfg.docs:
            endpoints.append("GET /docs")
        return {
            "nome": "chuvas-alerta-api",
            "descricao": "Alertas de chuva por CEP, município e UF (INMET + Defesa Civil).",
            "endpoints": endpoints,
            "cobertura": COBERTURA,
            "aviso": AVISO_EXEMPLO,
        }

    if cfg.docs:

        @app.get("/docs", include_in_schema=False)
        def docs() -> HTMLResponse:
            return HTMLResponse(_DOCS_HTML)

        @app.get("/docs/app.js", include_in_schema=False)
        def docs_js() -> PlainTextResponse:
            return PlainTextResponse(_DOCS_JS, media_type="text/javascript")

        @app.get("/docs/style.css", include_in_schema=False)
        def docs_css() -> PlainTextResponse:
            return PlainTextResponse(_DOCS_CSS, media_type="text/css")

    @app.get("/v1/alertas")
    def alertas(
        uf: str | None = Query(default=None, max_length=2),
        severidade_minima: str | None = Query(default=None, max_length=30),
    ) -> dict[str, Any]:
        sigla = normalizar_uf(uf) if uf else None
        resultado = obter_alertas()
        todos = resultado.alertas
        return envelope(
            resultado, filtrar(todos, uf=sigla, severidade_minima=severidade_minima), uf=sigla
        )

    @app.get("/v1/alertas/cep/{cep}")
    def por_cep(cep: str) -> dict[str, Any]:
        cep8 = normalizar_cep(cep)
        mun = municipio_por_cep(cep8)
        if mun is None:
            resultado = obter_alertas()
            return envelope(
                resultado,
                [],
                cep=cep8,
                municipio=None,
                mensagem=(
                    "CEP fora dos municípios cobertos por esta instância "
                    "(a faixa é a da capital, não da região metropolitana); "
                    "consulte o INMET e cadastre o CEP no SMS 40199 da Defesa Civil."
                ),
            )
        resultado = obter_alertas()
        todos = resultado.alertas
        return envelope(
            resultado,
            filtrar(todos, municipio_ibge=mun.codigo_ibge),
            cep=cep8,
            municipio={"nome": mun.nome, "uf": mun.uf, "codigo_ibge": mun.codigo_ibge},
        )

    @app.get("/v1/alertas/municipio/{nome}")
    def por_municipio(
        nome: str, uf: str | None = Query(default=None, max_length=2)
    ) -> dict[str, Any]:
        sigla = normalizar_uf(uf) if uf else None
        achados = buscar_municipios(nome, sigla)
        if not achados:
            raise HTTPException(
                status_code=404,
                detail=(
                    "município fora da cobertura por nome desta instância "
                    "(10 municípios do exemplo); use o filtro por UF, que "
                    "cobre a fonte real inteira, e confira nome/UF"
                ),
            )
        resultado_cache = obter_alertas()
        todos = resultado_cache.alertas
        resultado: list[dict] = []
        vistos: set[str] = set()
        for mun in achados:
            for alerta in filtrar(todos, municipio_ibge=mun.codigo_ibge):
                if alerta["id"] not in vistos:
                    vistos.add(alerta["id"])
                    resultado.append(alerta)
        return envelope(
            resultado_cache,
            resultado,
            municipios=[
                {"nome": m.nome, "uf": m.uf, "codigo_ibge": m.codigo_ibge} for m in achados
            ],
        )

    @app.get("/v1/historico")
    def historico_endpoint(
        limite_q: int = Query(default=50, ge=1, le=200, alias="limite"),
    ) -> dict[str, Any]:
        resultado = obter_alertas()
        todos = resultado.alertas
        return envelope(resultado, historico(todos, limite=limite_q))

    @app.get("/v1/municipios")
    def municipios() -> dict[str, Any]:
        return {
            "municipios": [
                {"nome": m.nome, "uf": m.uf, "codigo_ibge": m.codigo_ibge, "faixa_cep": m.faixa_cep}
                for m in MUNICIPIOS
            ],
            "aviso": COBERTURA,
        }

    @app.get("/v1/severidades")
    def severidades() -> dict[str, Any]:
        return {"severidades": ROTULO_SEVERIDADE}

    @app.post("/v1/webhooks/assinaturas", status_code=201)
    def criar_assinatura(
        pedido: PedidoAssinatura,
        request: Request,
        x_api_key: str | None = Security(_CHAVE_HEADER),
    ) -> dict[str, Any]:
        dono = exigir_escrita(request, x_api_key)
        url = validar_url_webhook(pedido.url)
        if pedido.severidade_minima not in ROTULO_SEVERIDADE:
            raise EntradaInvalida(
                "Severidade inválida: use perigo_potencial, perigo ou grande_perigo."
            )
        cep8 = normalizar_cep(pedido.cep) if pedido.cep else None
        sigla = normalizar_uf(pedido.uf) if pedido.uf else None
        if not cep8 and not sigla:
            raise EntradaInvalida("Informe cep ou uf para a assinatura.")
        # Segredo por assinatura: devolvido UMA vez, guardado CIFRADO com a
        # chave do servidor (B1) — é ele que assina cada entrega/teste.
        segredo = secrets.token_urlsafe(32)
        item = assinaturas.criar(
            {
                "url": url,
                "cep": cep8,
                "uf": sigla,
                "severidade_minima": pedido.severidade_minima,
                "segredo_cifrado": cifrar_segredo(chave_cifra, segredo),
                "dono": dono,
            }
        )
        log.info(
            "assinatura_criada id=%s uf=%s cep=%s",
            item["id"],
            (sigla or "").replace("\r", "").replace("\n", ""),
            (cep8 or "").replace("\r", "").replace("\n", ""),
        )
        expira = datetime.fromtimestamp(item["expira_em_ts"], tz=timezone.utc)
        return {
            "id": item["id"],
            "url": url,
            "cep": cep8,
            "uf": sigla,
            "severidade_minima": pedido.severidade_minima,
            "segredo": segredo,
            "expira_em": expira.isoformat(),
            "aviso": (
                "Guarde o segredo: ele não será mostrado de novo. Cada entrega "
                "leva X-Chuvas-Assinatura (HMAC-SHA256 de '<timestamp>.<corpo>' "
                "com ESTE segredo) e X-Chuvas-Evento (id único anti-replay). "
                f"A assinatura expira em {TTL_ASSINATURA_DIAS} dias."
            ),
        }

    @app.delete("/v1/webhooks/assinaturas/{assinatura_id}")
    def remover_assinatura(
        assinatura_id: str,
        request: Request,
        x_api_key: str | None = Security(_CHAVE_HEADER),
    ) -> dict[str, Any]:
        dono = exigir_escrita(request, x_api_key)
        if not assinaturas.remover(assinatura_id, dono):
            raise HTTPException(status_code=404, detail="assinatura não encontrada")
        seguro = assinatura_id.replace("\n", " ").replace("\r", " ")[:64]
        log.info("assinatura_removida id=%s", seguro)
        return {"removida": True, "id": assinatura_id}

    @app.post("/v1/webhooks/teste/{assinatura_id}")
    def testar_webhook(
        assinatura_id: str,
        request: Request,
        x_api_key: str | None = Security(_CHAVE_HEADER),
    ) -> dict[str, Any]:
        """Monta o payload de teste assinado com o segredo DA ASSINATURA e
        ENFILEIRA a entrega real no despachante (fila + retry + HMAC)."""
        dono = exigir_escrita(request, x_api_key)
        alvo = assinaturas.obter(assinatura_id, dono)
        if alvo is None:
            raise HTTPException(status_code=404, detail="assinatura não encontrada")
        segredo = decifrar_segredo(chave_cifra, alvo["segredo_cifrado"])
        if segredo is None:
            raise HTTPException(
                status_code=503, detail="segredo da assinatura ilegível; recrie a assinatura"
            )
        evento = {
            "evento": "alerta.teste",
            "id": secrets.token_hex(16),
            "dados_de_exemplo": True,
            "mensagem": "Entrega de teste do chuvas-alerta-api (não é alerta real).",
        }
        corpo = json.dumps(evento, ensure_ascii=False, separators=(",", ":")).encode()
        if despacho_ativo:
            enfileirado = despachante.enfileirar_evento(
                url=alvo["url"], segredo=segredo, evento_id=str(evento["id"]), dados=evento
            )
            entrega = "enfileirada" if enfileirado else "fila_cheia"
        else:
            entrega = "desativada_neste_ambiente"
        return {
            "entrega": entrega,
            "url": alvo["url"],
            "headers": {
                "Content-Type": "application/json",
                "X-Chuvas-Assinatura": assinar(segredo, corpo),
                "X-Chuvas-Evento": str(evento["id"]),
            },
            "corpo": evento,
            "aviso": (
                "Payload assinado e entrega enfileirada no despachante "
                "(retry com backoff; X-Chuvas-Evento estável entre tentativas)."
                if entrega == "enfileirada"
                else "Payload assinado; entrega não enfileirada: " + entrega + "."
            ),
        }

    app.state.metricas = {"requisicoes": 0, "erros5xx": 0}
    app.add_middleware(GZipMiddleware, minimum_size=1024)  # ESP-05/15 compressão
    app.add_middleware(ProtecoesASGI, cfg=cfg, limite=limite, metricas=app.state.metricas)
    return app
