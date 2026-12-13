"""Consulta de alertas por CEP, município e UF sobre um conjunto de alertas."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta, timezone

from .dados import (
    ALERTAS_EXEMPLO,
    MUNICIPIOS,
    PESO_SEVERIDADE,
    SEVERIDADES,
    UF_CODIGO_IBGE,
    UFS,
    Alerta,
    Municipio,
)

_FUSO_BRASILIA = timezone(timedelta(hours=-3))

_CEP_RE = re.compile(r"^(\d{5})-?(\d{3})$")


class EntradaInvalida(ValueError):
    """Entrada do usuário inválida — mensagem segura para devolver em pt-BR."""


def normalizar_cep(cep: str) -> str:
    """Aceita '30130-010' ou '30130010'; devolve 8 dígitos. Rejeita o resto."""
    if not isinstance(cep, str) or len(cep) > 20:
        raise EntradaInvalida("CEP inválido: informe 8 dígitos, com ou sem hífen.")
    m = _CEP_RE.match(cep.strip())
    if not m:
        raise EntradaInvalida("CEP inválido: informe 8 dígitos, com ou sem hífen.")
    return m.group(1) + m.group(2)


def normalizar_uf(uf: str) -> str:
    if not isinstance(uf, str):
        raise EntradaInvalida("UF inválida: informe a sigla com 2 letras.")
    sigla = uf.strip().upper()
    if sigla not in UFS:
        raise EntradaInvalida(f"UF inválida: '{sigla[:4]}' não é uma unidade federativa.")
    return sigla


def _sem_acento(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    ).lower()


def municipio_por_cep(cep8: str) -> Municipio | None:
    prefixo = cep8[:5]
    for mun in MUNICIPIOS:
        if mun.faixa_cep[0] <= prefixo <= mun.faixa_cep[1]:
            return mun
    return None


def buscar_municipios(nome: str, uf: str | None = None) -> list[Municipio]:
    if not isinstance(nome, str) or not (2 <= len(nome.strip()) <= 80):
        raise EntradaInvalida("Município inválido: informe de 2 a 80 caracteres.")
    alvo = _sem_acento(nome.strip())
    achados = [m for m in MUNICIPIOS if alvo in _sem_acento(m.nome)]
    if uf:
        achados = [m for m in achados if m.uf == uf]
    return achados


def _momento(texto: str) -> datetime:
    """ISO -> aware; sem fuso assume -03:00 (defesa em profundidade B2:
    mesmo um alerta montado à mão nunca derruba a consulta)."""
    momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=_FUSO_BRASILIA)
    return momento


def situacao(alerta: Alerta, agora: datetime) -> str:
    inicio = _momento(alerta.inicio)
    fim = _momento(alerta.fim)
    if agora < inicio:
        return "futuro"
    if agora > fim:
        return "encerrado"
    return "vigente"


def filtrar(
    alertas: tuple[Alerta, ...] | list[Alerta],
    *,
    agora: datetime | None = None,
    municipio_ibge: str | None = None,
    uf: str | None = None,
    severidade_minima: str | None = None,
    somente_vigentes: bool = True,
) -> list[dict]:
    """Filtra e ordena: maior severidade primeiro, depois fim mais próximo."""
    if severidade_minima is not None and severidade_minima not in SEVERIDADES:
        raise EntradaInvalida("Severidade inválida: use perigo_potencial, perigo ou grande_perigo.")
    momento = agora or datetime.now(timezone.utc)
    # UF pelo prefixo IBGE (B7): cobre qualquer município da fonte real,
    # não só os 10 do dataset de exemplo.
    prefixo_uf = UF_CODIGO_IBGE.get(uf) if uf else None
    resultado: list[tuple[int, str, dict]] = []
    for alerta in alertas:
        try:
            sit = situacao(alerta, momento)
        except (ValueError, TypeError):
            continue  # alerta com vigência ilegível nunca derruba a lista
        if somente_vigentes and sit != "vigente":
            continue
        if municipio_ibge and municipio_ibge not in alerta.municipios:
            continue
        if prefixo_uf is not None and not any(
            codigo.startswith(prefixo_uf) for codigo in alerta.municipios
        ):
            continue
        if (
            severidade_minima
            and PESO_SEVERIDADE[alerta.severidade] < PESO_SEVERIDADE[severidade_minima]
        ):
            continue
        resultado.append((-PESO_SEVERIDADE[alerta.severidade], alerta.fim, alerta.para_dict(sit)))
    resultado.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in resultado]


def historico(
    alertas: tuple[Alerta, ...] | list[Alerta] = ALERTAS_EXEMPLO,
    *,
    agora: datetime | None = None,
    limite: int = 50,
) -> list[dict]:
    momento = agora or datetime.now(timezone.utc)
    todos = []
    for alerta in alertas:
        try:
            todos.append(alerta.para_dict(situacao(alerta, momento)))
        except (ValueError, TypeError):
            continue
    todos.sort(key=lambda a: a["inicio"], reverse=True)
    return todos[: max(1, min(limite, 200))]
