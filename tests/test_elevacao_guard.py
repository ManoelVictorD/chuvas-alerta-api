"""Elevação onda 11 (16/12/2026): guarda anti-innerHTML dinâmico no demo,
anti-monolito de UI (>800 linhas) e frescor de dados (A87/A88/A89).
Pausa de design 10:26: nenhum arquivo de interface alterado nesta onda."""

import json
import pathlib
import re
from datetime import date

RAIZ = pathlib.Path(__file__).resolve().parent.parent
UI = [RAIZ / "demo" / "app.js", RAIZ / "demo" / "index.html"]


def test_sem_innerhtml_dinamico_no_demo():
    for arquivo in UI:
        codigo = arquivo.read_text()
        assert not re.search(r"\.(innerHTML|outerHTML)\s*\+?=", codigo), arquivo
        assert "document.write" not in codigo, arquivo
        assert "dangerouslySetInnerHTML" not in codigo, arquivo


def test_sem_monolito_de_ui():
    for arquivo in UI:
        linhas = arquivo.read_text().count("\n") + 1
        assert linhas <= 800, f"{arquivo}: {linhas} linhas"


def test_frescor_dataset_exemplo_declarado_e_datado():
    # Dataset embarcado é EXEMPLO declarado (não é alerta atual); a fonte
    # real é o INMET ao vivo. Marca datada com teto de revisão de 365 dias.
    dados = json.loads((RAIZ / "data" / "alertas-exemplo.json").read_text())
    assert dados["dataset"].startswith("exemplo-")
    marca = date.fromisoformat(dados["dataset"].removeprefix("exemplo-").rsplit(".", 1)[0])
    assert 0 <= (date.today() - marca).days <= 365
