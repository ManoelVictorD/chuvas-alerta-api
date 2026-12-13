"""Cliente real da fonte pública de avisos do INMET (quando há rede).

Contrato honesto: se a fonte não responder, responder fora do formato ou
não estiver configurada, o chamador usa o dataset de exemplo ROTULADO —
nunca inventa alerta como se fosse real.

A URL é configurável (``CHUVAS_FONTE_URL``), mas o host precisa estar na
allowlist de domínios oficiais — a API nunca busca URL arbitrária do
usuário (SSRF). O parsing é defensivo: qualquer desvio de formato vira
``FonteIndisponivel``.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import urlparse

from .dados import SEVERIDADES, Alerta

HOSTS_OFICIAIS = frozenset({"apiprevmet3.inmet.gov.br", "avisos.inmet.gov.br"})
URL_PADRAO = "https://apiprevmet3.inmet.gov.br/avisos/ativos"
TIMEOUT_SEGUNDOS = 8
MAX_BYTES = 2_000_000

_SEVERIDADE_POR_COR = {
    "amarelo": "perigo_potencial",
    "laranja": "perigo",
    "vermelho": "grande_perigo",
}


class FonteIndisponivel(Exception):
    """A fonte real não respondeu de forma utilizável."""


def _baixar(url: str) -> bytes:  # pragma: no cover - rede real
    requisicao = urllib.request.Request(  # noqa: S310 - host validado na allowlist
        url, headers={"Accept": "application/json", "User-Agent": "chuvas-alerta-api/1.0"}
    )
    with urllib.request.urlopen(  # noqa: S310  # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected -- host validado na allowlist oficial antes da chamada
        requisicao, timeout=TIMEOUT_SEGUNDOS
    ) as resposta:
        return resposta.read(MAX_BYTES + 1)


def _converter(item: object, indice: int) -> Alerta:
    if not isinstance(item, dict):
        raise FonteIndisponivel("item fora do formato esperado")
    titulo = str(item.get("titulo") or item.get("evento") or "").strip()
    inicio = str(item.get("inicio") or item.get("data_inicio") or "").strip()
    fim = str(item.get("fim") or item.get("data_fim") or "").strip()
    if not titulo or not inicio or not fim:
        raise FonteIndisponivel("aviso sem título ou vigência")
    cor = str(item.get("cor") or item.get("severidade") or "").strip().lower()
    severidade = _SEVERIDADE_POR_COR.get(cor, cor)
    if severidade not in SEVERIDADES:
        severidade = "perigo_potencial"
    municipios_brutos = item.get("municipios") or item.get("geocodes") or []
    municipios: list[str] = []
    if isinstance(municipios_brutos, list):
        for mun in municipios_brutos[:6000]:
            codigo = mun.get("geocode") if isinstance(mun, dict) else mun
            texto = str(codigo).strip()
            if texto.isdigit() and len(texto) == 7:
                municipios.append(texto)
    return Alerta(
        id=str(item.get("id") or f"inmet-{indice}"),
        titulo=titulo[:200],
        tipo=str(item.get("tipo") or "chuvas_intensas")[:40],
        severidade=severidade,
        fonte_orgao="INMET",
        inicio=inicio,
        fim=fim,
        municipios=tuple(municipios),
        descricao=str(item.get("descricao") or item.get("riscos") or "")[:1000],
        recomendacoes=(
            "Em emergência, ligue 199 (Defesa Civil) ou 193 (Bombeiros).",
            "Para receber alertas oficiais por SMS, envie seu CEP para 40199.",
        ),
        chuva_mm_h=str(item.get("chuva") or "")[:120],
        exemplo=False,
    )


def buscar_alertas_reais(
    url: str = URL_PADRAO, baixar: Callable[[str], bytes] | None = None
) -> list[Alerta]:
    """Busca avisos ativos na fonte oficial. Levanta FonteIndisponivel."""
    partes = urlparse(url)
    if partes.scheme != "https" or (partes.hostname or "") not in HOSTS_OFICIAIS:
        raise FonteIndisponivel("URL da fonte fora da allowlist oficial")
    try:
        bruto = (baixar or _baixar)(url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FonteIndisponivel(f"fonte inacessível: {type(exc).__name__}") from exc
    if len(bruto) > MAX_BYTES:
        raise FonteIndisponivel("resposta da fonte grande demais")
    try:
        dados = json.loads(bruto.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FonteIndisponivel("resposta da fonte não é JSON válido") from exc
    itens = dados.get("avisos") if isinstance(dados, dict) else dados
    if not isinstance(itens, list):
        raise FonteIndisponivel("formato da fonte não reconhecido")
    return [_converter(item, i) for i, item in enumerate(itens[:500])]
