"""Verificação do console silencioso na demo (A39 / regra 24).

Sobe a demo num servidor HTTP local, abre no Chromium headless via Playwright
e lê o console DE VERDADE: qualquer mensagem (log, info, warning ou error),
qualquer pageerror e qualquer requisição que falhe reprova o check.

Uso:
    python scripts/console_check.py [--url http://127.0.0.1:8137] [--dir demo]

Sem --url, o script sobe o servidor sozinho na porta 8137 e o derruba no fim.
Sem --dir, serve o diretório demo/ do repositório.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import os
import sys
import threading
from pathlib import Path


def check(url: str) -> list[str]:
    """Abre a URL no Chromium headless e devolve as mensagens do console.

    O executável vem de CHROMIUM_EXECUTABLE (ex.: /usr/bin/google-chrome no
    runner do GitHub Actions, ou o headless shell do cache do Playwright).
    Sem ele, o Playwright usa o Chromium que ele mesmo instalou.
    """
    from playwright.sync_api import sync_playwright

    executable = os.environ.get("CHROMIUM_EXECUTABLE")
    problems: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=executable)
        page = browser.new_page()
        page.on("console", lambda msg: problems.append(f"console.{msg.type}: {msg.text}"))
        page.on("pageerror", lambda exc: problems.append(f"pageerror: {exc}"))
        page.on("requestfailed", lambda req: problems.append(f"requestfailed: {req.url}"))
        page.goto(url, wait_until="networkidle")
        page.wait_for_timeout(500)
        # Interação básica: atalhos + consulta manual por CEP.
        botoes = page.query_selector_all(".atalhos button")
        for botao in botoes:
            botao.click()
            page.wait_for_timeout(200)
        page.fill("#cep", "30130-010")
        page.click("#botao-consultar")
        page.wait_for_timeout(500)
        browser.close()
    return problems


def serve(directory: Path) -> tuple[http.server.ThreadingHTTPServer, int]:
    """Sobe o servidor numa porta livre (porta 0 = o SO escolhe)."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, int(server.server_address[1])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Console silencioso na demo (A39).")
    parser.add_argument("--url", default=None)
    parser.add_argument("--dir", default=None)
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    demo_dir = Path(args.dir) if args.dir else repo_root / "demo"
    url = args.url
    server = None
    if url is None:
        server, port = serve(demo_dir)
        url = f"http://127.0.0.1:{port}/index.html"

    problems = check(url)
    if server is not None:
        server.shutdown()
    if problems:
        print(f"FALHA (A39): {len(problems)} mensagem(ns) no console em {url}:")
        for problem in problems:
            print(f"  - {problem}")
        return 1
    print(f"OK (A39): console totalmente silencioso em {url} (0 mensagens).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
