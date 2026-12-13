# Política de Segurança — chuvas-alerta-api

## Versões suportadas

| Versão | Suporte |
|---|---|
| 1.x | ✅ correções de segurança |

## Como reportar uma vulnerabilidade

Use o **private vulnerability reporting** do GitHub (aba Security →
"Report a vulnerability") ou escreva para victorduarterabelo@gmail.com.
Não abra issue pública com detalhe explorável antes da correção.
Resposta inicial em até 7 dias; correção publicada com crédito ao relator,
se desejado.

## Práticas aplicadas

- Nenhum segredo no código (Gitleaks + TruffleHog verificados em CI).
- Dependências fixadas, auditadas (pip-audit, Trivy, Socket.dev, Dependabot).
- SAST bloqueante (Semgrep + CodeQL security-extended) e DAST (ZAP) no site.
- API: validação estrita de CEP/UF/severidade, limite de corpo, rate
  limiting, headers de segurança, erro genérico sem vazar detalhe, chave de
  API obrigatória em produção (fail-closed).
- Webhook: destino validado contra SSRF (HTTPS público, porta 443, DNS
  conferido), assinatura HMAC-SHA256 com timestamp, anti-replay por id de
  evento; segredo da assinatura guardado só como hash.
- Fonte externa: host em allowlist oficial (INMET), timeout e teto de bytes,
  parsing defensivo; sem fonte real, dataset de exemplo rotulado.
- Demonstração web: CSP restritiva, sem recursos externos, console silencioso.
