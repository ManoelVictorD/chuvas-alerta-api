# Changelog

## 1.0.0 — 2026-12-13

- Primeira versão pública: alertas de chuva por CEP/município/UF com
  severidade (escala INMET), vigência e histórico.
- Dataset de exemplo versionado e rotulado + cliente real da fonte pública
  do INMET (allowlist de host, fallback honesto para o exemplo).
- Webhook de assinatura com HMAC-SHA256, anti-replay e validação anti-SSRF.
- API FastAPI com OpenAPI, CLI, Docker e explorador web no GitHub Pages
  (consulta simulada no navegador).
- CI completo de Cybersecurity e 56 testes + fuzzing (CEP/webhook).
