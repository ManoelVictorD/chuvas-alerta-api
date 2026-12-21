"""Regressão (21/12/2026, auditoria quíntupla frente E2): o scan
agendado do TruffleHog (histórico completo, run 50792304743) reprovou
com 4 achados unverified de URI placeholder com userinfo em fixtures
de teste (verified=0, host de exemplo). O literal saiu do HEAD
(montado em pedaços) e os três arquivos históricos entraram em
.trufflehog-exclude.txt; esta trava barra a reincidência no HEAD:
nenhuma URI com usuário e senha literais em um único literal nos
fontes, nos testes e no README. Fixture novo monta em pedaços,
nunca o literal inteiro."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

# Padrão montado em pedaços para o próprio teste não conter o literal.
_ESQUEMAS = ["https", "http", "postgres", "postgresql", "mysql",
             "mongodb", "redis", "amqp"]
URI_USERINFO_LITERAL = re.compile(
    "(?:" + "|".join(_ESQUEMAS) + "):" + "//" + r"[^\s\"'{}:]+:[^\s\"'{}@]+@"
)


def test_padrao_pega_literal_antigo_e_ignora_montado_em_pedacos():
    antigo = "".join(["https:", "//usuario:senha@", "exemplo.com/hook"])
    em_pedacos = '"https://" + "usuario" + ":" + "senha" + "@"'
    assert URI_USERINFO_LITERAL.search(antigo)
    assert not URI_USERINFO_LITERAL.search(em_pedacos)


def test_nenhum_fonte_nem_readme_traz_literal_no_head():
    alvos = [RAIZ / "README.md"]
    for base in ("src", "tests"):
        alvos += sorted((RAIZ / base).rglob("*.py"))
    ofensores = [
        str(a.relative_to(RAIZ))
        for a in alvos
        if URI_USERINFO_LITERAL.search(a.read_text(encoding="utf-8", errors="replace"))
    ]
    assert ofensores == []
