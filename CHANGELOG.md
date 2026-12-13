# Changelog

## 1.0.1 — 2026-12-13

- Correções da auditoria quíntupla (Frente 1): segredo de webhook guardado
  cifrado e usado na assinatura do teste (sem fallback conhecido); fonte
  INMET valida tipos/datas (naive assume -03:00, item inválido descartado,
  sem redirect, porta 443 e sem credenciais); anti-SSRF por `is_global`
  (CGNAT bloqueado); teto de corpo contando o stream (chunked); escrita
  fail-closed sem chave (só dev+loopback); `/docs` local sem CDN e
  desligado fora de dev; faixas de CEP da capital (Caucaia/São José fora)
  e filtro de UF por prefixo IBGE.
- Headers de segurança em todas as respostas (HSTS, Permissions-Policy,
  COOP/COEP, Retry-After), CORS só leitura, rate limit com memória
  limitada, assinaturas com dono/TTL/quota e log de auditoria, demo só
  com vigentes e datas relativas, erro 422 sem eco do input, OpenAPI com
  security scheme `X-API-Key`.
- Supply chain: requirements com hashes sha256 (`--require-hashes`),
  ferramentas via pipx com versão fixada, atheris fixado com hashes,
  Dockerfile sem pip/setuptools no final, pre-commit por SHA, trava A51
  recusando allowlist no Gitleaks, Socket nos dois requirements.

## 1.0.0 — 2026-12-13

- Primeira versão pública: alertas de chuva por CEP/município/UF com
  severidade (escala INMET), vigência e histórico.
- Dataset de exemplo versionado e rotulado + cliente real da fonte pública
  do INMET (allowlist de host, fallback honesto para o exemplo).
- Webhook de assinatura com HMAC-SHA256, anti-replay e validação anti-SSRF.
- API FastAPI com OpenAPI, CLI, Docker e explorador web no GitHub Pages
  (consulta simulada no navegador).
- CI completo de Cybersecurity e testes + fuzzing (CEP/webhook).
