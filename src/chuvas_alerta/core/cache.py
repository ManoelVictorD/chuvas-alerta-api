"""Cache da fonte real: single-flight FORA do lock + idade/stale honestos.

Auditoria 14/12 (importante 2 e melhoria 6):
- A busca na fonte (timeout de 8 s) NÃO segura o lock: um líder busca fora
  do lock (single-flight); quem chega durante a busca recebe o dado atual
  sinalizado como ``stale`` em vez de serializar atrás da fonte lenta.
  Sem dado nenhum, espera o líder (com teto) em vez de disparar N buscas.
- Dado velho nunca é apresentado como fresco: todo resultado carrega
  ``idade_segundos``, ``stale`` (passou do TTL) e ``degradado`` (passou do
  teto de idade ou a fonte nunca respondeu). Em falha da fonte o carimbo
  do dado NÃO é renovado — a idade continua crescendo e visível.
- Após falha, nova tentativa só depois do backoff (não martela a fonte).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

TTL_SEGUNDOS = 300.0  # fresco por 5 min
DEGRADADO_APOS_SEGUNDOS = 1800.0  # teto: acima disso, degradado=true
BACKOFF_FALHA_SEGUNDOS = 60.0  # espera mínima entre tentativas após falha
ESPERA_LIDER_SEGUNDOS = 15.0  # teto de espera de quem não tem dado nenhum


@dataclass(frozen=True)
class ResultadoCache:
    alertas: list
    fonte: str  # "inmet" | "exemplo"
    idade_segundos: int | None  # idade do dado real; None sem dado real
    stale: bool
    degradado: bool
    # Alertas reais vistos pela primeira vez nesta busca (só o líder que
    # buscou com sucesso os recebe) — é o gatilho do despachante webhook.
    novos: list = field(default_factory=list)


class CacheAlertas:
    """Cache thread-safe da fonte real com busca fora do lock."""

    def __init__(
        self,
        exemplo: list,
        *,
        ttl: float = TTL_SEGUNDOS,
        degradado_apos: float = DEGRADADO_APOS_SEGUNDOS,
        backoff_falha: float = BACKOFF_FALHA_SEGUNDOS,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._exemplo = list(exemplo)
        self._ttl = ttl
        self._degradado_apos = degradado_apos
        self._backoff_falha = backoff_falha
        self._relogio = relogio
        self._lock = threading.Lock()
        self._busca_terminou = threading.Event()
        self._busca_terminou.set()
        self._buscando = False
        self._alertas: list | None = None  # último dado REAL obtido
        self._obtido_em: float | None = None  # relógio monotônico da obtenção
        self._ultima_falha_em: float | None = None
        self._ids_conhecidos: set[str] = set()

    def _resultado_locked(self, agora: float, novos: list | None = None) -> ResultadoCache:
        if self._alertas is None or self._obtido_em is None:
            # Fonte real nunca respondeu: exemplo rotulado e degradado.
            return ResultadoCache(
                alertas=list(self._exemplo),
                fonte="exemplo",
                idade_segundos=None,
                stale=False,
                degradado=True,
                novos=novos or [],
            )
        idade = max(0.0, agora - self._obtido_em)
        return ResultadoCache(
            alertas=self._alertas,
            fonte="inmet",
            idade_segundos=int(idade),
            stale=idade >= self._ttl,
            degradado=idade >= self._degradado_apos,
            novos=novos or [],
        )

    def obter(self, buscar: Callable[[], list]) -> ResultadoCache:
        """Devolve o cache, renovando fora do lock quando vencido.

        ``buscar`` levanta exceção em falha da fonte (ex.: FonteIndisponivel).
        """
        while True:
            agora = self._relogio()
            with self._lock:
                fresco = (
                    self._alertas is not None
                    and self._obtido_em is not None
                    and agora - self._obtido_em < self._ttl
                )
                em_backoff = (
                    self._ultima_falha_em is not None
                    and agora - self._ultima_falha_em < self._backoff_falha
                )
                if fresco or em_backoff:
                    return self._resultado_locked(agora)
                if self._buscando:
                    if self._alertas is not None:
                        # Tem dado (velho): entrega já, sinalizado stale —
                        # nunca espera a fonte lenta atrás do lock.
                        return self._resultado_locked(agora)
                    evento = self._busca_terminou
                else:
                    self._buscando = True
                    self._busca_terminou.clear()
                    evento = None
            if evento is not None:
                # Sem dado nenhum: espera o líder (teto) e reavalia.
                evento.wait(ESPERA_LIDER_SEGUNDOS)
                continue
            # Líder: busca FORA do lock.
            try:
                reais = buscar()
            except Exception:  # noqa: BLE001 - falha da fonte vira stale/exemplo
                with self._lock:
                    self._buscando = False
                    self._ultima_falha_em = self._relogio()
                    self._busca_terminou.set()
                    # Carimbo do dado NÃO renova: idade segue crescendo.
                    return self._resultado_locked(self._relogio())
            with self._lock:
                agora = self._relogio()
                ids = {str(getattr(a, "id", "")) for a in reais}
                novos = [a for a in reais if str(getattr(a, "id", "")) not in self._ids_conhecidos]
                self._ids_conhecidos = ids
                self._alertas = list(reais)
                self._obtido_em = agora
                self._ultima_falha_em = None
                self._buscando = False
                self._busca_terminou.set()
                return self._resultado_locked(agora, novos=novos)

    def instantaneo(self) -> dict[str, Any]:
        """Estado para diagnóstico/teste (sem expor os alertas)."""
        with self._lock:
            return {
                "tem_dado_real": self._alertas is not None,
                "buscando": self._buscando,
                "ids_conhecidos": len(self._ids_conhecidos),
            }
