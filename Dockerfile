# chuvas-alerta-api — imagem Docker (A24).
#
# Base Alpine (mesma escolha do comunica-anpd): mínima, sem os pacotes do
# Debian bookworm que o Trivy reprova sem correção disponível — krb5,
# systemd, ncurses, perl, pam, sqlite do SO e zlib 1.2.13 (CVE-2023-45853
# só existe correção no zlib 1.3; o bookworm nunca vai receber). O
# `apt-get upgrade` foi tentado antes: corrigiu zlib (DLA-4951-1) e
# util-linux (DLA-4976-1), mas deixou dezenas de HIGH/CRITICAL sem
# versão corrigida no bookworm. No Alpine o conjunto é mínimo e o
# `apk upgrade` resolve o resto.
#
# Imagem fixada por digest (Scorecard Pinned-Dependencies, A25):
# python:3.12-alpine =
# sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612
# (manifest list, verificado em 11/12/2026 no registry Docker Hub).
# O Dependabot (ecossistema docker) mantém o digest atualizado.
FROM python:3.12-alpine@sha256:f78d4aeebc7903c6a445e7480e2d765dc0f67e6d235564e66f1f556172e60612

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/src

# Atualiza os pacotes do SO e remove os wheels empacotados do ensurepip
# (setuptools e pip da base têm CVEs próprias e o Trivy lê o METADATA
# deles mesmo sem uso em runtime — não há instalação de pacotes dentro
# do container). Scorecard PinnedDependencies: nada de
# `pip install --upgrade pip setuptools` sem pin/hash.
RUN apk update \
    && apk upgrade --no-cache \
    && rm -rf /usr/local/lib/python3.12/ensurepip/_bundled

WORKDIR /app

COPY requirements.txt .
# --require-hashes: só artefato com hash conferido entra na imagem.
# Depois da instalação, pip e setuptools são removidos: nada em runtime
# instala pacote, e as versões da base têm CVEs que o Trivy reprova.
# Remove também os SBOMs de build dos wheels (pip/_vendor/bom.cdx.json
# lista o setuptools do ambiente de build do pip, não o instalado).
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
    && python -m pip uninstall -y pip setuptools \
    && find /usr/local/lib/python3.12/site-packages -name "bom.cdx.json" -delete

COPY src/ ./src/
COPY pyproject.toml README.md ./

RUN adduser -D -u 10001 app \
    && mkdir -p /app/data \
    && chown -R app:app /app
USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

# O servidor escuta em 0.0.0.0 dentro do container (o CLI local usa 127.0.0.1).
# Chave e canais via variáveis de ambiente — nunca na imagem (B5).
CMD ["python", "-m", "uvicorn", "chuvas_alerta.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
