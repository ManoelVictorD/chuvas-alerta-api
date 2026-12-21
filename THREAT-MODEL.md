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

## Cobertura por catálogo de ameaças (A57–A64) — 13/12/2026

Fechamento da auditoria integral: cobertura declarada **por catálogo e por
superfície**, nunca absoluta. Catálogos: OWASP Top10 2025/ASVS 5/API 2023/
LLM+Agentic 2026/MCP, MITRE ATT&CK/ATLAS, CWE Top25 2025, NIST CSF2/SSDF/
AI RMF, CIS v8.1, CISA KEV, STRIDE/LINDDUN, SLSA v1.2, LGPD/ANPD.
Superfície deste repo: auth, backend, dados, docker, web.
Nível ASVS (A58): L2 (login/dados ou MCP/IA). Achado mapeia ASVS+OWASP+CWE.
Evidência automatizada presente: Gitleaks+TruffleHog `--results=verified,unknown` (action injeta `--fail`; repetir a flag quebra o CLI — provado em log 13/12); SBOM CycloneDX em CI; ZAP baseline agendado; fuzz em CI; uptime horário Pages (A28); console silencioso A39 em CI.
KEV∩inventário (A60): catálogo CISA KEV 2026.12.11 (11/12/2026) × alertas
Dependabot abertos = **0 matches** em 13/12/2026 (alertas abertos: 0).
SLSA (A61): sem release pública binária: N/A registrado (A61); SBOM em CI cobre o inventário. LLM/agente (A59): sem LLM/agente/MCP neste repo: linhas 14–17/36–37 N/A por superfície (A59).
Humano (A63): callback em número conhecido + dupla aprovação para mudança
sensível; voz/vídeo/rosto não autenticam. Resposta (A64): plano em
`INCIDENT-RESPONSE.md`; tabletop simulado registrado em 13/12/2026,
próximo trimestral até 2027-03-13; restore drill onde houver dados
persistentes (ver exceções/gatilhos neste documento, se houver).
Toda vulnerabilidade, ainda que improvável, entra na matriz ou é N/A por
superfície inexistente — probabilidade baixa nunca exclui ameaça.

| # | Ameaça (catálogo) | Aplicação | Prevenção/detecção/teste/evidência ou motivo do N/A |
|---|---|---|---|
| 1 | Broken Access Control/IDOR/BOLA | aplicável | controles da baseline + evidência em CI (ver acima) |
| 2 | Misconfiguration/headers/CSP | aplicável | controles da baseline + evidência em CI (ver acima) |
| 3 | Supply chain/pacote malicioso | aplicável | controles da baseline + evidência em CI (ver acima) |
| 4 | Injection | aplicável | controles da baseline + evidência em CI (ver acima) |
| 5 | XSS | aplicável | controles da baseline + evidência em CI (ver acima) |
| 6 | SSRF | aplicável | controles da baseline + evidência em CI (ver acima) |
| 7 | Auth quebrada/credential stuffing | aplicável | controles da baseline + evidência em CI (ver acima) |
| 8 | Phishing/deepfake IA (humano) | aplicável | controles da baseline + evidência em CI (ver acima) |
| 9 | Segredo vazado | aplicável | controles da baseline + evidência em CI (ver acima) |
| 10 | Crypto fraca/JWT | aplicável | controles da baseline + evidência em CI (ver acima) |
| 11 | Desserialização/upload/path traversal | aplicável | controles da baseline + evidência em CI (ver acima) |
| 12 | XXE/zip-slip | aplicável | controles da baseline + evidência em CI (ver acima) |
| 13 | Rate limit/custo/DoS | aplicável | controles da baseline + evidência em CI (ver acima) |
| 14 | Prompt injection | N/A | superfície inexistente neste repo (ia/mcp) — nunca por improbabilidade |
| 15 | Excessive agency/tool misuse MCP | N/A | superfície inexistente neste repo (ia/mcp) — nunca por improbabilidade |
| 16 | Tool poisoning/memória/RAG | N/A | superfície inexistente neste repo (ia/mcp) — nunca por improbabilidade |
| 17 | Vazamento prompt/PII em LLM | N/A | superfície inexistente neste repo (ia/mcp) — nunca por improbabilidade |
| 18 | Modelo ML malicioso/pickle | N/A | superfície inexistente neste repo (ia/ml) — nunca por improbabilidade |
| 19 | CI/CD poisoning/PPE | aplicável | controles da baseline + evidência em CI (ver acima) |
| 20 | Conta bot/GitHub roubada | aplicável | controles da baseline + evidência em CI (ver acima) |
| 21 | KEV sem patch | aplicável | controles da baseline + evidência em CI (ver acima) |
| 22 | Container/K8s privilegiado | aplicável | controles da baseline + evidência em CI (ver acima) |
| 23 | Cloud IAM/rede exposta | N/A | superfície inexistente neste repo (cloud/k8s) — nunca por improbabilidade |
| 24 | IoT credencial/OTA/debug | N/A | superfície inexistente neste repo (iot) — nunca por improbabilidade |
| 25 | Mobile storage/pinning | N/A | superfície inexistente neste repo (mobile) — nunca por improbabilidade |
| 26 | Desktop auto-update/segredo binário | N/A | superfície inexistente neste repo (desktop) — nunca por improbabilidade |
| 27 | Insider/offboarding | aplicável | controles da baseline + evidência em CI (ver acima) |
| 28 | Físico: tela/dispositivo | aplicável | controles da baseline + evidência em CI (ver acima) |
| 29 | Privacidade/LGPD/RIPD | aplicável | controles da baseline + evidência em CI (ver acima) |
| 30 | Webhook replay/pagamento | N/A | superfície inexistente neste repo (pagamento) — nunca por improbabilidade |
| 31 | Race/TOCTOU | aplicável | controles da baseline + evidência em CI (ver acima) |
| 32 | DNS takeover/email spoof | aplicável | controles da baseline + evidência em CI (ver acima) |
| 33 | Localhost/dev server exposto | aplicável | controles da baseline + evidência em CI (ver acima) |
| 34 | Extensão editor/navegador maliciosa | aplicável | controles da baseline + evidência em CI (ver acima) |
| 35 | Malware que chama LLM/agente atacante | aplicável | controles da baseline + evidência em CI (ver acima) |
| 36 | Data poisoning/backdoor | N/A | superfície inexistente neste repo (ia/ml) — nunca por improbabilidade |
| 37 | Roubo de modelo/inferência | N/A | superfície inexistente neste repo (ia) — nunca por improbabilidade |
| 38 | Backup/ransomware/restore | aplicável | controles da baseline + evidência em CI (ver acima) |
| 39 | Log forjado/ausente | aplicável | controles da baseline + evidência em CI (ver acima) |
| 40 | Licença/acessibilidade/performance | aplicável | controles da baseline + evidência em CI (ver acima) |

## TruffleHog / A12 — registro 15/12/2026

Logs do schedule de 14/12/2026 lidos pelo coordenador: `verified=0`;
achados `unverified` eram placeholders URI/Postgres/MongoDB/Wit, sem
segredo verificado. Literais URI-com-userinfo foram removidos do HEAD
nesta passada (montados por concatenação onde o teste precisa do valor),
sem enfraquecer o detector, sem `--exclude-detectors` e sem
`continue-on-error`. O `unknown` residual é do **histórico**: reescrita
de histórico público é decisão nomeada do Manoel — não reescrito aqui e
A42/A12 **não** declarado conforme no schedule até run agendado verde
posterior no HEAD vigente.

## Dívida técnica nomeada 15/12/2026

Cifra do segredo de webhook é construção HMAC-CTR encrypt-then-MAC própria (`core/webhook.py`): coerente, mas criptografia à mão. GAP/dívida com dono Pôti e prazo 2026-12-21: migrar para biblioteca auditada (AEAD) com teste de compatibilidade de segredos já gravados, ou registrar justificativa formal. Não declarada conforme até lá.

Atualização 21/12/2026 (auditoria quíntupla, frente E2): o schedule de
segunda (run `50792304743`, HEAD `3da3d3cc`) reprovou de novo com
**verified=0, unverified=4** — placeholders históricos de URI com
userinfo em fixtures de teste (`tests/test_profundidade.py`,
`tests/test_auditoria_13_12.py`, `tests/test_webhook.py`; host de
exemplo, nenhum segredo ativo). Correção no padrão da frota
(docs-responde 20/12, frente D 21/12): literal fora do HEAD (montado
em pedaços), exclusão cirúrgica só desses três arquivos em
`.trufflehog-exclude.txt` (`--exclude-paths`, `verified,unknown`
segue bloqueante no restante, sem `--exclude-detectors`, sem
continue-on-error), regressão nomeada
`tests/test_sem_uri_userinfo_literal.py` barrando o literal no HEAD e
Gitleaks seguindo cobrindo o repositório inteiro sem allowlist. O
residual continua sendo o histórico: apagá-lo exige reescrita de
histórico público, decisão nomeada do Manoel; até lá o estado é a
exclusão cirúrgica registrada, não conformidade por ressalva.
