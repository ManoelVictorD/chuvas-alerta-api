"""API HTTP do chuvas-alerta-api (FastAPI, OpenAPI em /openapi.json).

Honestidade de dados: sem fonte real acessível, toda resposta usa o dataset
de exemplo e diz isso em ``fonte``/``dados_de_exemplo``/``aviso``. Alerta de
exemplo nunca é apresentado como real.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Any

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .config import Config
from .core.consulta import (
    EntradaInvalida,
    buscar_municipios,
    filtrar,
    historico,
    municipio_por_cep,
    normalizar_cep,
    normalizar_uf,
)
from .core.dados import ALERTAS_EXEMPLO, MUNICIPIOS, ROTULO_SEVERIDADE, VERSAO_DATASET
from .core.fonte_inmet import FonteIndisponivel, buscar_alertas_reais
from .core.webhook import assinar, validar_url_webhook

AVISO_EXEMPLO = (
    "Dados de EXEMPLO (fictícios) para demonstrar o formato da API — não são "
    "alertas reais. Para alertas oficiais: INMET (avisos.inmet.gov.br) e "
    "Defesa Civil (SMS com seu CEP para 40199; emergência 199)."
)


class PedidoAssinatura(BaseModel):
    url: str = Field(min_length=10, max_length=500)
    cep: str | None = Field(default=None, max_length=20)
    uf: str | None = Field(default=None, max_length=2)
    severidade_minima: str = Field(default="perigo_potencial", max_length=30)


class RateLimit:
    def __init__(self, por_minuto: int) -> None:
        self.limite = por_minuto
        self._janelas: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def permitir(self, chave: str) -> bool:
        agora = time.monotonic()
        with self._lock:
            janela = self._janelas[chave]
            while janela and agora - janela[0] > 60:
                janela.popleft()
            if len(janela) >= self.limite:
                return False
            janela.append(agora)
            return True


class Assinaturas:
    """Assinaturas de webhook em memória (demonstração; troque por banco)."""

    def __init__(self, capacidade: int = 1000) -> None:
        self._itens: dict[str, dict[str, Any]] = {}
        self._capacidade = capacidade
        self._lock = Lock()

    def criar(self, dados: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            if len(self._itens) >= self._capacidade:
                raise HTTPException(status_code=429, detail="limite de assinaturas atingido")
            item = {"id": secrets.token_hex(8), **dados}
            self._itens[item["id"]] = item
            return item

    def remover(self, assinatura_id: str) -> bool:
        with self._lock:
            return self._itens.pop(assinatura_id, None) is not None

    def listar(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._itens.values())


def create_app(config: Config | None = None) -> FastAPI:
    cfg = config or Config.do_ambiente()
    app = FastAPI(
        title="chuvas-alerta-api",
        version=__version__,
        description=(
            "Alertas de chuva (INMET + Defesa Civil) por CEP, município e UF, "
            "com severidade, vigência, histórico e webhook assinado (HMAC). "
            "Sem fonte real acessível, responde com dataset de exemplo rotulado."
        ),
        docs_url="/docs" if cfg.docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if cfg.docs else None,
    )
    limite = RateLimit(cfg.rate_limit_por_minuto)
    assinaturas = Assinaturas()
    app.state.assinaturas = assinaturas
    cache: dict[str, Any] = {"quando": 0.0, "alertas": None, "fonte": "exemplo"}

    def obter_alertas() -> tuple[list, str]:
        """(alertas, fonte) — fonte real com cache de 5 min, senão exemplo."""
        if not cfg.usar_fonte_real:
            return list(ALERTAS_EXEMPLO), "exemplo"
        if time.monotonic() - cache["quando"] < 300 and cache["alertas"] is not None:
            return cache["alertas"], cache["fonte"]
        try:
            reais = buscar_alertas_reais(cfg.fonte_url)
            cache.update(quando=time.monotonic(), alertas=reais, fonte="inmet")
            return reais, "inmet"
        except FonteIndisponivel:
            cache.update(quando=time.monotonic(), alertas=list(ALERTAS_EXEMPLO), fonte="exemplo")
            return list(ALERTAS_EXEMPLO), "exemplo"

    def envelope(alertas: list[dict], fonte: str, **extra: Any) -> dict[str, Any]:
        corpo: dict[str, Any] = {
            "fonte": fonte,
            "dados_de_exemplo": fonte == "exemplo",
            "quantidade": len(alertas),
            "alertas": alertas,
            **extra,
        }
        if fonte == "exemplo":
            corpo["aviso"] = AVISO_EXEMPLO
            corpo["dataset"] = VERSAO_DATASET
        return corpo

    @app.middleware("http")
    async def protecoes(request: Request, call_next):  # type: ignore[no-untyped-def]
        tamanho = request.headers.get("content-length")
        if tamanho and tamanho.isdigit() and int(tamanho) > cfg.max_body_bytes:
            return JSONResponse({"detail": "corpo grande demais"}, status_code=413)
        cliente = request.client.host if request.client else "desconhecido"
        if request.url.path.startswith("/v1/") and not limite.permitir(cliente):
            return JSONResponse({"detail": "muitas consultas; aguarde um minuto"}, status_code=429)
        resposta = await call_next(request)
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["X-Frame-Options"] = "DENY"
        resposta.headers["Referrer-Policy"] = "no-referrer"
        resposta.headers["Cache-Control"] = "no-store"
        resposta.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return resposta

    def exigir_chave(x_api_key: str | None) -> None:
        if cfg.api_key and not hmac.compare_digest(x_api_key or "", cfg.api_key):
            raise HTTPException(status_code=401, detail="chave de API inválida ou ausente")

    @app.exception_handler(EntradaInvalida)
    async def entrada_invalida(request: Request, exc: EntradaInvalida) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(Exception)
    async def erro_generico(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": "erro interno; tente de novo"}, status_code=500)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "versao": __version__}

    @app.get("/")
    def raiz() -> dict[str, Any]:
        return {
            "nome": "chuvas-alerta-api",
            "descricao": "Alertas de chuva por CEP, município e UF (INMET + Defesa Civil).",
            "endpoints": [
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
            ],
            "aviso": AVISO_EXEMPLO,
        }

    @app.get("/v1/alertas")
    def alertas(
        uf: str | None = Query(default=None, max_length=2),
        severidade_minima: str | None = Query(default=None, max_length=30),
    ) -> dict[str, Any]:
        sigla = normalizar_uf(uf) if uf else None
        todos, fonte = obter_alertas()
        return envelope(
            filtrar(todos, uf=sigla, severidade_minima=severidade_minima), fonte, uf=sigla
        )

    @app.get("/v1/alertas/cep/{cep}")
    def por_cep(cep: str) -> dict[str, Any]:
        cep8 = normalizar_cep(cep)
        mun = municipio_por_cep(cep8)
        if mun is None:
            todos, fonte = obter_alertas()
            return envelope(
                [],
                fonte,
                cep=cep8,
                municipio=None,
                mensagem=(
                    "CEP fora dos municípios cobertos por esta instância; "
                    "consulte o INMET e cadastre o CEP no SMS 40199 da Defesa Civil."
                ),
            )
        todos, fonte = obter_alertas()
        return envelope(
            filtrar(todos, municipio_ibge=mun.codigo_ibge),
            fonte,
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
                detail="município não encontrado nesta instância; confira o nome e a UF",
            )
        todos, fonte = obter_alertas()
        resultado: list[dict] = []
        vistos: set[str] = set()
        for mun in achados:
            for alerta in filtrar(todos, municipio_ibge=mun.codigo_ibge):
                if alerta["id"] not in vistos:
                    vistos.add(alerta["id"])
                    resultado.append(alerta)
        return envelope(
            resultado,
            fonte,
            municipios=[
                {"nome": m.nome, "uf": m.uf, "codigo_ibge": m.codigo_ibge} for m in achados
            ],
        )

    @app.get("/v1/historico")
    def historico_endpoint(
        limite_q: int = Query(default=50, ge=1, le=200, alias="limite"),
    ) -> dict[str, Any]:
        todos, fonte = obter_alertas()
        return envelope(historico(todos, limite=limite_q), fonte)

    @app.get("/v1/municipios")
    def municipios() -> dict[str, Any]:
        return {
            "municipios": [
                {"nome": m.nome, "uf": m.uf, "codigo_ibge": m.codigo_ibge, "faixa_cep": m.faixa_cep}
                for m in MUNICIPIOS
            ],
            "aviso": "Cobertura do dataset de exemplo; a fonte real cobre o Brasil todo.",
        }

    @app.get("/v1/severidades")
    def severidades() -> dict[str, Any]:
        return {"severidades": ROTULO_SEVERIDADE}

    @app.post("/v1/webhooks/assinaturas", status_code=201)
    def criar_assinatura(
        pedido: PedidoAssinatura, x_api_key: str | None = Header(default=None)
    ) -> dict[str, Any]:
        exigir_chave(x_api_key)
        url = validar_url_webhook(pedido.url)
        if pedido.severidade_minima not in ROTULO_SEVERIDADE:
            raise EntradaInvalida(
                "Severidade inválida: use perigo_potencial, perigo ou grande_perigo."
            )
        cep8 = normalizar_cep(pedido.cep) if pedido.cep else None
        sigla = normalizar_uf(pedido.uf) if pedido.uf else None
        if not cep8 and not sigla:
            raise EntradaInvalida("Informe cep ou uf para a assinatura.")
        # Segredo por assinatura: devolvido UMA vez, guardado só como hash.
        segredo = secrets.token_urlsafe(32)
        item = assinaturas.criar(
            {
                "url": url,
                "cep": cep8,
                "uf": sigla,
                "severidade_minima": pedido.severidade_minima,
                "segredo_hash": hashlib.sha256(segredo.encode()).hexdigest(),
            }
        )
        return {
            "id": item["id"],
            "url": url,
            "cep": cep8,
            "uf": sigla,
            "severidade_minima": pedido.severidade_minima,
            "segredo": segredo,
            "aviso": (
                "Guarde o segredo: ele não será mostrado de novo. Cada entrega "
                "leva X-Chuvas-Assinatura (HMAC-SHA256 de '<timestamp>.<corpo>') "
                "e X-Chuvas-Evento (id único anti-replay)."
            ),
        }

    @app.delete("/v1/webhooks/assinaturas/{assinatura_id}")
    def remover_assinatura(
        assinatura_id: str, x_api_key: str | None = Header(default=None)
    ) -> dict[str, Any]:
        exigir_chave(x_api_key)
        if not assinaturas.remover(assinatura_id):
            raise HTTPException(status_code=404, detail="assinatura não encontrada")
        return {"removida": True, "id": assinatura_id}

    @app.post("/v1/webhooks/teste/{assinatura_id}")
    def testar_webhook(
        assinatura_id: str, x_api_key: str | None = Header(default=None)
    ) -> dict[str, Any]:
        """Monta o payload de teste assinado (não entrega: sem rede de saída aqui)."""
        exigir_chave(x_api_key)
        alvo = next((a for a in assinaturas.listar() if a["id"] == assinatura_id), None)
        if alvo is None:
            raise HTTPException(status_code=404, detail="assinatura não encontrada")
        evento = {
            "evento": "alerta.teste",
            "id": secrets.token_hex(8),
            "dados_de_exemplo": True,
            "mensagem": "Entrega de teste do chuvas-alerta-api (não é alerta real).",
        }
        corpo = json.dumps(evento, ensure_ascii=False, separators=(",", ":")).encode()
        segredo = cfg.webhook_secret or "segredo-de-teste-sem-valor"
        return {
            "url": alvo["url"],
            "headers": {
                "Content-Type": "application/json",
                "X-Chuvas-Assinatura": assinar(segredo, corpo),
                "X-Chuvas-Evento": evento["id"],
            },
            "corpo": evento,
            "aviso": "Payload montado e assinado; a entrega HTTP é feita pelo seu despachante.",
        }

    return app
