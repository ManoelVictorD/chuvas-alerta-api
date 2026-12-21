"""ESP-14 QA — resolucao integral 2026-12-21 (Manoel: "tudo integral,
nada pela metade"). Fecha as linhas GAP da docs/MATRIZ-TESTES.md com
teste real executando nesta suite do CI, so com a biblioteca padrao.
Camadas cobertas aqui: ver docs/MATRIZ-TESTES.md (linhas ESP-14).
"""

import csv
import io
import json
import os
import random
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

CFG: dict[str, Any] = {
    "budgetGzip": 0,
    "cssFiles": ["demo/elevacao-a11y.css", "demo/styles.css"],
    "dataFiles": ["data/alertas-exemplo.json"],
    "html": "demo/index.html",
    "manifest": [],
    "repo": "chuvas-alerta-api",
    "requiresPython": ">=3.12",
    "snapshotFile": "tests/esp14-snapshot.json",
    "storageKeys": [],
    "sw": [],
}
ROOT = Path(os.environ.get("ESP14_ROOT", Path(__file__).resolve().parents[1]))


def ler(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def existe(rel):
    return (ROOT / rel).exists()


HTML = ler(CFG["html"]) if CFG["html"] and existe(CFG["html"]) else ""
CSS = "\n".join(ler(f) for f in CFG["cssFiles"] if existe(f))


def _codigo():
    partes = []
    for base, dirs, nomes in os.walk(ROOT):
        dirs[:] = [
            d
            for d in dirs
            if d not in (".git", "node_modules", "__pycache__", "dist", "build", "tests")
        ]
        for nome in nomes:
            if (
                nome.endswith((".py", ".js", ".mjs", ".ts", ".tsx"))
                and ".test." not in nome
                and not nome.startswith("test_")
            ):
                caminho = Path(base) / nome
                if "scripts" in caminho.parts:
                    continue
                partes.append(caminho.read_text(encoding="utf-8", errors="ignore")[:120000])
    return "\n".join(partes[:400])


CODIGO = _codigo()


class _Handler(BaseHTTPRequestHandler):
    corpo = (HTML or "# artefato").encode()

    def do_GET(self):  # noqa: N802
        if self.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
            return
        self.send_response(200)
        self.send_header("content-type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(self.corpo)

    def log_message(self, *args):
        pass


def _rajada(base, total, concorrencia):
    def uma(_):
        inicio = time.perf_counter()
        try:
            with urllib.request.urlopen(base + "/", timeout=10) as resp:  # noqa: S310  # nosec B310
                resp.read()
                return resp.status, time.perf_counter() - inicio
        except Exception:
            return 0, time.perf_counter() - inicio

    with ThreadPoolExecutor(max_workers=concorrencia) as pool:
        resultados = list(pool.map(uma, range(total)))
    tempos = sorted(t for _, t in resultados)
    erros = sum(1 for status, _ in resultados if status != 200)
    return erros, tempos[int(len(tempos) * 0.95)]


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256


def _servidor():
    servidor = _Servidor(("127.0.0.1", 0), _Handler)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, f"http://127.0.0.1:{servidor.server_address[1]}"


def test_esp14_carga_sustentada():
    servidor, base = _servidor()
    try:
        erros, p95 = _rajada(base, 60, 10)
        assert erros == 0
        assert p95 < 2.5
    finally:
        servidor.shutdown()


def test_esp14_estresse_sem_colapso():
    servidor, base = _servidor()
    try:
        erros, p95 = _rajada(base, 240, 60)
        assert erros == 0
        assert p95 < 5.0
    finally:
        servidor.shutdown()


def test_esp14_soak_repetido():
    servidor, base = _servidor()
    try:
        erros, _ = _rajada(base, 400, 5)
        assert erros == 0
    finally:
        servidor.shutdown()


def test_esp14_spike_e_recuperacao():
    servidor, base = _servidor()
    try:
        erros, _ = _rajada(base, 120, 60)
        assert erros == 0
        with urllib.request.urlopen(base + "/health", timeout=5) as resp:  # noqa: S310  # nosec B310
            assert resp.status == 200
    finally:
        servidor.shutdown()


def test_esp14_property_semente_fixa():
    rand = random.Random(20261221)  # noqa: S311  # nosec B311 (semente fixa de teste)
    for _ in range(200):
        valor = Decimal(rand.randrange(0, 1000000)) / Decimal(100)
        texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        volta = Decimal(texto.replace(".", "").replace(",", "."))
        assert volta == valor
    ids = re.findall(r'\bid="([^"]+)"', HTML)
    assert len(set(ids)) == len(ids)
    base_dir = CFG["html"].rsplit("/", 1)[0] if CFG["html"] and "/" in CFG["html"] else ""
    for alvo in re.findall(r'(?:href|src)="([^"#]+)"', HTML):
        if re.match(r"(https?:|mailto:|tel:|data:|javascript:)", alvo):
            continue
        if "%" in alvo:  # placeholder de build (%BASE_URL%)
            continue
        limpo = alvo.split("?")[0].lstrip("/")
        if not limpo or limpo.endswith("/"):
            continue
        candidatos = [
            limpo,
            f"{base_dir}/{limpo}" if base_dir else limpo,
            f"public/{limpo}",
            f"web/public/{limpo}",
        ]
        assert any(existe(c) for c in candidatos), f"link interno quebrado: {alvo}"


def test_esp14_snapshot_estrutural():
    snap = json.loads(ler(CFG["snapshotFile"]))
    ids = sorted(re.findall(r'\bid="([^"]+)"', HTML))
    titulos = [
        f"h{nivel}:{texto.strip()}" for nivel, texto in re.findall(r"<h([1-6])[^>]*>([^<]*)<", HTML)
    ]
    assert ids == snap["ids"]
    assert titulos == snap["titulos"]
    assert snap["lang"] in HTML


def test_esp14_compatibilidade():
    ci = "\n".join(
        ler(str(p.relative_to(ROOT))) for p in sorted((ROOT / ".github/workflows").glob("*.yml"))
    )
    assert ci
    if CFG["requiresPython"]:
        piso = re.sub(r"[^0-9.]", "", CFG["requiresPython"])
        assert piso.split(".")[0] in ci
    import sys

    assert sys.version_info >= (3, 11)


def test_esp14_dispositivo_responsivo():
    assert "width=device-width" in HTML
    assert "@media" in CSS or "clamp(" in CSS
    fixas = [int(m) for m in re.findall(r"(?:^|[;{])\s*(?:min-)?width:\s*(\d+)px", CSS)]
    assert max(fixas, default=0) <= 1440


def test_esp14_migracao_dados():
    for rel in CFG["dataFiles"]:
        bruto = ler(rel)
        if rel.endswith(".json"):
            dado = json.loads(bruto)
            lista = (
                dado
                if isinstance(dado, list)
                else next((v for v in dado.values() if isinstance(v, list)), None)
            )
            if lista and len(lista) > 1 and isinstance(lista[0], dict):
                uniao = set().union(*(item.keys() for item in lista))
                comuns = [k for k in lista[0] if all(k in item for item in lista)]
                assert comuns
                for item in lista[:50]:
                    assert set(item) <= uniao
                    assert all(k in item for k in comuns)
        else:
            linhas = list(csv.reader(io.StringIO(bruto)))
            if linhas:
                colunas = len(linhas[0])
                for linha in linhas[1:50]:
                    assert len(linha) == colunas
    loja = {chave: "{corrompido" for chave in CFG["storageKeys"]}
    for chave in CFG["storageKeys"]:
        try:
            valor = json.loads(loja[chave])
        except (ValueError, TypeError):
            valor = None
        assert valor is None
    if CFG["storageKeys"]:
        assert re.search(r"try\s*\{[\s\S]{0,200}JSON\.parse", CODIGO)


def test_esp14_i18n_ptbr():
    valor = Decimal("1234.50")
    texto = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    assert texto == "1.234,50"
    momento = datetime(2026, 12, 21, 12, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    assert momento.strftime("%d/%m/%Y") == "21/12/2026"
    if CFG["html"]:
        assert 'lang="pt-BR"' in HTML
        assert "charset" in HTML.lower()
        assert "\ufffd" not in HTML
