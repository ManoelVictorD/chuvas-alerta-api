# Threat Model — chuvas-alerta-api

## Ativos
- Integridade dos alertas (ninguém pode injetar alerta falso nem fazer
  exemplo passar por real).
- Segredos: chave de API, segredo de webhook de cada assinatura.
- A rede interna de quem hospeda (webhook não pode virar SSRF).
- Disponibilidade da API (rate limit) e do site de demonstração.

## Ameaças e controles
| Ameaça | Controle |
|---|---|
| Alerta de exemplo confundido com real | `dados_de_exemplo: true`, `fonte`, aviso em toda resposta e na demo; IDs `exemplo-*` |
| SSRF via URL de webhook | HTTPS, porta 443, sem credenciais, host público, DNS resolvido e todos os IPs conferidos com `is_global` (privado/loopback/link-local/CGNAT/metadados e formas que embutem IPv4 recusados); URL normalizada, controles percent-encoded recusados |
| DNS rebinding | IPs conferidos na validação; quem entrega deve reconferir na conexão (documentado) |
| Replay de entrega | Timestamp na assinatura (janela 5 min) + id de evento único registrado no verificador |
| Forja de entrega | HMAC-SHA256 com segredo por assinatura, comparação em tempo constante |
| Vazamento de segredo | Segredo por assinatura mostrado uma vez, guardado cifrado (encrypt-then-MAC com chave do servidor) e usado na assinatura; nada em log; dono/TTL/quota por assinatura |
| Fonte externa comprometida/lenta | Allowlist de host oficial (https, 443, sem credenciais, sem seguir redirect), timeout 8 s, teto 2 MB, parsing defensivo com validação de tipos/datas (item inválido descartado), cache 5 min com lock e stale, fallback rotulado |
| Abuso/DoS | Rate limit por IP com memória limitada e Retry-After, teto de corpo contando o stream incl. chunked (413), quota/TTL de assinaturas, escrita fail-closed sem chave, paginação do histórico |
| Injeção via CEP/município | Validação estrita (regex/formato), sem SQL, saída JSON escapada; demo usa textContent |
| XSS na demo | CSP `default-src 'self'`, sem recursos externos, frame-buster, console silencioso (A39) |
| Supply chain | Deps com hashes sha256 (`--require-hashes`), pip-audit/Trivy/Socket (runtime+dev), Actions por SHA + actions.lock, Gitleaks com trava anti-allowlist/TruffleHog, pre-commit por SHA |

## Fora de escopo
- Entrega HTTP do webhook (despachante do hospedeiro, que deve reconferir o
  DNS na conexão e não seguir redirect para host privado).
- Persistência das assinaturas (memória nesta versão; troque por banco com
  as mesmas validações).
- Precisão meteorológica: a fonte oficial é o INMET/Defesa Civil.

## Resposta a incidente
Revogar `CHUVAS_API_KEY`/segredos afetados, girar assinaturas, publicar
correção com changelog e avisar pelo SECURITY.md (PVR/e-mail).

- **Canary token (A49) PLANTADA 13/12/2026:** https://canarytokens.com/static/traffic/feedback/fokarhrx6vyit9vld2z4rmmcf/post.jsp — alerta para o e-mail de monitoramento do mantenedor se acessada. Tipo URL (nunca credencial); nunca acessada por nós.
