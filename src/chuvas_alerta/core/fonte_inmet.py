"""Cliente real da fonte pública de avisos do INMET (quando há rede).

Contrato honesto: se a fonte não responder, responder fora do formato ou
não estiver configurada, o chamador usa o dataset de exemplo ROTULADO —
nunca inventa alerta como se fosse real.

A URL é configurável (``CHUVAS_FONTE_URL``), mas o host precisa estar na
allowlist de domínios oficiais, sem credenciais e só na porta 443 — a API
nunca busca URL arbitrária do usuário (SSRF) e nunca segue redirect (um
redirect do host oficial para outro host é recusado, não seguido). O
parsing é defensivo: tipo errado, data inválida/sem fuso tratável ou
``fim < inicio`` descarta o item (contado); se nenhum item presta, vira
``FonteIndisponivel``. Data sem fuso é assumida como horário de Brasília
(-03:00), documentado — nunca derruba os endpoints (auditoria 13/12, B2).
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from .dados import SEVERIDADES, Alerta

HOSTS_OFICIAIS = frozenset({"apiprevmet3.inmet.gov.br", "avisos.inmet.gov.br"})
URL_PADRAO = "https://apiprevmet3.inmet.gov.br/avisos/ativos"
TIMEOUT_SEGUNDOS = 8
MAX_BYTES = 2_000_000
MAX_ITENS = 500
MAX_MUNICIPIOS_POR_ALERTA = 6000
FUSO_BRASILIA = timezone(timedelta(hours=-3))

_SEVERIDADE_POR_COR = {
    "amarelo": "perigo_potencial",
    "laranja": "perigo",
    "vermelho": "grande_perigo",
}


class FonteIndisponivel(Exception):
    """A fonte real não respondeu de forma utilizável."""


def validar_url_fonte(url: str) -> str:
    """Allowlist estrita: https, host oficial, sem userinfo, porta 443."""
    if not isinstance(url, str) or len(url) > 500:
        raise FonteIndisponivel("URL da fonte inválida")
    try:
        partes = urlparse(url.strip())
        porta = partes.port
    except ValueError:
        raise FonteIndisponivel("URL da fonte inválida") from None
    if partes.scheme != "https" or (partes.hostname or "").lower() not in HOSTS_OFICIAIS:
        raise FonteIndisponivel("URL da fonte fora da allowlist oficial")
    if partes.username or partes.password:
        raise FonteIndisponivel("URL da fonte não pode conter credenciais")
    if porta not in (None, 443):
        raise FonteIndisponivel("URL da fonte só pode usar a porta 443")
    return url.strip()


class _SemRedirect(urllib.request.HTTPRedirectHandler):
    """Redirect nunca é seguido: 3xx vira HTTPError -> FonteIndisponivel."""

    def redirect_request(self, _req, _fp, _code, _msg, headers, _newurl):  # type: ignore[no-untyped-def]
        return None


def _baixar(url: str) -> bytes:  # pragma: no cover - rede real
    # A URL já passou por validar_url_fonte (allowlist oficial, https, 443,
    # sem credenciais) e o opener não segue redirect: não é URL arbitrária.
    requisicao = urllib.request.Request(  # noqa: S310 # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected -- URL validada na allowlist oficial (validar_url_fonte) antes da chamada
        url, headers={"Accept": "application/json", "User-Agent": "chuvas-alerta-api/1.0"}
    )
    opener = urllib.request.build_opener(_SemRedirect)
    with opener.open(requisicao, timeout=TIMEOUT_SEGUNDOS) as resposta:  # noqa: S310 # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected -- idem: allowlist oficial + sem redirect
        return resposta.read(MAX_BYTES + 1)


def _texto(item: dict, *chaves: str, limite: int) -> str:
    for chave in chaves:
        valor = item.get(chave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()[:limite]
    return ""


def _data(valor: object) -> datetime:
    """ISO 8601 -> datetime aware. Sem fuso/só-data: assume -03:00."""
    if not isinstance(valor, str) or not valor.strip() or len(valor) > 40:
        raise FonteIndisponivel("vigência fora do formato esperado")
    texto = valor.strip().replace("Z", "+00:00")
    try:
        momento = datetime.fromisoformat(texto)
    except ValueError:
        raise FonteIndisponivel("vigência fora do formato esperado") from None
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=FUSO_BRASILIA)
    return momento


def _converter(item: object, indice: int) -> Alerta:
    if not isinstance(item, dict):
        raise FonteIndisponivel("item fora do formato esperado")
    titulo = _texto(item, "titulo", "evento", limite=200)
    if not titulo:
        raise FonteIndisponivel("aviso sem título")
    inicio = _data(item.get("inicio") or item.get("data_inicio"))
    fim = _data(item.get("fim") or item.get("data_fim"))
    if fim < inicio:
        raise FonteIndisponivel("vigência invertida (fim antes do início)")
    cor = _texto(item, "cor", "severidade", limite=30).lower()
    severidade = _SEVERIDADE_POR_COR.get(cor, cor)
    if severidade not in SEVERIDADES:
        severidade = "perigo_potencial"
    municipios_brutos = item.get("municipios") or item.get("geocodes") or []
    municipios: list[str] = []
    if isinstance(municipios_brutos, list):
        for mun in municipios_brutos[:MAX_MUNICIPIOS_POR_ALERTA]:
            codigo = mun.get("geocode") if isinstance(mun, dict) else mun
            texto = str(codigo).strip() if isinstance(codigo, (str, int)) else ""
            if texto.isdigit() and len(texto) == 7 and texto not in municipios:
                municipios.append(texto)
    id_bruto = item.get("id")
    id_texto = str(id_bruto)[:80] if isinstance(id_bruto, (str, int)) else f"inmet-{indice}"
    return Alerta(
        id=id_texto,
        titulo=titulo,
        tipo=_texto(item, "tipo", limite=40) or "chuvas_intensas",
        severidade=severidade,
        fonte_orgao="INMET",
        inicio=inicio.isoformat(),
        fim=fim.isoformat(),
        municipios=tuple(municipios),
        descricao=_texto(item, "descricao", "riscos", limite=1000),
        recomendacoes=(
            "Em emergência, ligue 199 (Defesa Civil) ou 193 (Bombeiros).",
            "Para receber alertas oficiais por SMS, envie seu CEP para 40199.",
        ),
        chuva_mm_h=_texto(item, "chuva", limite=120),
        exemplo=False,
    )


def buscar_alertas_reais(
    url: str = URL_PADRAO, baixar: Callable[[str], bytes] | None = None
) -> list[Alerta]:
    """Busca avisos ativos na fonte oficial. Levanta FonteIndisponivel.

    Item individual inválido é descartado (nunca derruba a resposta nem
    envenena o cache); se a fonte só traz item inválido, indisponível.
    """
    url_validada = validar_url_fonte(url)
    try:
        bruto = (baixar or _baixar)(url_validada)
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
    alertas: list[Alerta] = []
    descartados = 0
    for i, item in enumerate(itens[:MAX_ITENS]):
        try:
            alertas.append(_converter(item, i))
        except FonteIndisponivel:
            descartados += 1
    if itens and not alertas:
        raise FonteIndisponivel(f"fonte sem nenhum aviso utilizável ({descartados} descartados)")
    return alertas
