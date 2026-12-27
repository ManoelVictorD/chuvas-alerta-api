# Especialistas por disciplina — chuvas-alerta-api

Vereditos ESP-01–21 (A110/F93) sobre a árvore desta passada, base HEAD `07cb67abde27a5c0e32084ca4fec210eb16f98ce`;
o CI do novo HEAD e a reauditoria mecânica confirmam o veredito publicado.
Domínio: alertas de chuva por CEP/município/UF (INMET+Defesa Civil). Identidade: céu escuro, textura de chuva, severidade por cor.
Método: cada departamento aplicável prova repertório (referência de elite do
arsenal/skill), método nomeado, critério verificável e evidência executável;
divergência resolve-se por evidência da disciplina, nunca por média.

| ID | Departamento | Veredito | Referência → método/critério → evidência |
|---|---|---|---|
| ESP-01 | Produto/requisitos | PASSA | app-ideas + dor real do programa → critério de aceite por dor nomeada → README/THREAT-MODEL descrevem dor, limites e não-objetivos. Dor: alertas de chuva por CEP/município/UF (INMET+Defesa Civil). |
| ESP-02 | Arquitetura de software | PASSA | system-design-primer (arsenal §2) → fronteiras núcleo puro × interface → núcleo testável separado da UI; docs/architecture quando aplicável. |
| ESP-03 | UX/UI/design system | PASSA | awesome-design-systems + awesome-design (arsenal §3) → tokens próprios + screenshot 1440/768/390 olhado → tests/visual-baselines/{desktop,tablet,mobile}.png + scripts/visual-qa-check.mjs. Identidade própria: céu escuro, textura de chuva, severidade por cor; estados carregando/vazio/erro exercitados. |
| ESP-04 | Front-end | PASSA | MDN + console zero A39/A96 → console/pageerror/requestfailed = 0 nos 3 viewports → visual-qa-check.mjs reprova qualquer mensagem; console-check no CI. |
| ESP-05 | Back-end/API | PASSA | OWASP API Security Top 10 → validação no servidor, erro sem vazamento → suíte de API/adversarial no CI. Superfície: API FastAPI + webhook assinado. |
| ESP-06 | Dados/BI | PASSA | ColorBrewer + ECharts/D3 (arsenal BI) → hierarquia visual, frescor e proveniência do dado → dataset versionado + teste de frescor/estrutura. Dados: dataset de alertas com frescor. |
| ESP-07 | Mobile/PWA | N/A — demo web sem PWA instalável | superfície inexistente nomeada; nenhum código dessa superfície no repo |
| ESP-08 | Desktop | N/A — sem app desktop | superfície inexistente nomeada; nenhum código dessa superfície no repo |
| ESP-09 | IoT/embarcado | N/A — sem hardware | superfície inexistente nomeada; nenhum código dessa superfície no repo |
| ESP-10 | Cloud/DevOps/SRE | PASSA | SRE Workbook + custo zero → CI completo, timeout por job, actions pinadas por SHA → .github/workflows/ci.yml + actions.lock. |
| ESP-11 | Segurança ofensiva | PASSA | OWASP WSTG + PayloadsAllTheThings → abuse cases e testes adversariais reais → testes adversarial/fuzz no CI. |
| ESP-12 | Segurança defensiva/AppSec | PASSA | OWASP CheatSheetSeries → SAST/DAST/SCA/secret-scan + canário A49 → CodeQL/Semgrep/Trivy/gitleaks/ZAP no CI. |
| ESP-13 | Privacidade/LGPD/governança IA | PASSA | LGPD + guias ANPD → minimização, base legal e limite declarado → THREAT-MODEL + textos de limite na UI. |
| ESP-14 | QA/testes todas camadas | PASSA | matriz de 51 camadas + A109 antecipatórios → cobertura com threshold, mutação, axe, visual, estados → CI: coverage/mutação/axe/visual-qa/estados. resolução ESP-14 2026-12-21: 18 linhas GAP da MATRIZ-TESTES fechadas (11 teste novo no CI, 5 evidência existente citada, 2 N/A por superfície); matriz sem GAP. |
| ESP-15 | Performance | PASSA | web.dev Core Web Vitals → budget medido (bytes/load) como ratchet → performance-budget/elevacao-ui no CI. |
| ESP-16 | Acessibilidade | PASSA | WCAG 2.2 AA + a11yproject → axe critical/serious = 0 nos 3 viewports → visual-qa-check.mjs (axe-core) reprova critical/serious. |
| ESP-17 | Código limpo/higiene | PASSA | A107 (lint/format/type/TODO/monolito) → lint+type reais no CI, TODO com dono, sem monolito >800 → CI lint/typecheck ou mypy; reauditoria higiene-codigo-limpo. |
| ESP-18 | Documentação/DX | PASSA | docs executáveis → README com uso real e limites honestos → README + docs/DESIGN.md/AUDITORIA-ESPECIALIZADA.md. |
| ESP-19 | Release/supply chain | PASSA | SLSA + SBOM CycloneDX → deps pinadas, SBOM, rollback por commit → sbom/scorecard/dependency-review no CI. |
| ESP-20 | Observabilidade/incidente | PASSA | runbook + INCIDENT-RESPONSE → erro visível com recuperação, sem falha silenciosa → estado erro exercitado no visual-qa; INCIDENT-RESPONSE.md quando há serviço. |
| ESP-21 | Dados/ML/IA | N/A — sem ML; alerta vem de fonte oficial/regra | superfície inexistente nomeada; nenhum código dessa superfície no repo |

## Matriz de cobertura e cadeia referência → decisão → evidência (A108)

| Contemplado (já existia, preservado) | Inserido agora (17/12/2026) |
|---|---|
| baseline A1–A106, CI de segurança, testes, identidade própria | estado carregando real, QA visual 3 viewports com baseline, console zero provado, axe onde faltava, A107–A110 |

- Referência: arsenal §3 (design systems/a11y) + WCAG 2.2 → decisão: placeholder
  carregando acessível e gate visual-qa 1440/768/390 neste domínio (céu escuro, textura de chuva, severidade por cor) →
  evidência: `scripts/visual-qa-check.mjs`, `tests/visual-baselines/`, CI verde do novo HEAD.
- Referência: OWASP CheatSheetSeries → decisão: erro sempre visível com recuperação,
  nunca falha silenciosa → evidência: estado erro exercitado no visual-qa.

## Arsenal 17/12/2026 — referência → decisão → evidência (29 referências, 345→374)

- mocasus/unprompted + darkroomengineering/satus → arquétipo nomeado
  "central de alerta meteorológico", filtro anti-genérico medido por screenshot 1440/768/390 olhado
  → evidência `tests/visual-baselines/` + folha de contato do grupo.
- style-dictionary/terrazzo + fatihaydost/brand-identity-skill →
  tokens CSS próprios como fonte única já existente; decisão de não
  adicionar compilador de token sem medição (build atual já emite os
  tokens) → evidência stylesheet do repo + identidade no screenshot.
- ubuwaits/beautiful-web-type → tipografia com prova visual nos 3
  viewports → evidência baselines desktop/tablet/mobile.
- frankxai/awesome-motion-design-agent-skills → QA de motion/interface
  pelo gate visual-qa (console zero, overflow zero, axe) → evidência
  `scripts/visual-qa-check.mjs` no CI.
- workersio/breakscale → falha observável: estado erro visível com
  recuperação, nunca falha silenciosa → evidência estado erro
  exercitado no visual-qa.
- Série/BI: série de alertas por severidade.
- IA Aplicada: N/A sem IA (fonte oficial).
- turf/h3 N/A: consulta por CEP/município sem mapa de calor.
- anchore/grype → supply chain já coberta por Trivy/SBOM no CI;
  decisão de não duplicar scanner sem ganho medido. kyverno N/A:
  sem Kubernetes. authelia ver acima/N/A sem SSO multi-serviço.
- 3D/shader (r3f-scroll-rig, glsl-studies, shader-skills, glslViewer,
  gre/gl-react, orillusion, huashu-motion) N/A: sem WebGL/shader/vídeo
  de lançamento nesta superfície; williamngan/pts contemplado como
  vocabulário geométrico onde há gráfico/radar, sem dependência nova.
- Watchlist sem licença (edge-ai-for-beginners, Qwen-SVG) NÃO usada
  como referência aprovada.

## Elevação aplicada em 2026-12-18 (ESP-01–21 + catálogo de boas práticas)

Aplicado e verificado nesta passada (sem parecer aguardando decisão):
CONTRIBUTING, CODE_OF_CONDUCT, SUPPORT, templates de issue/PR, CODEOWNERS,
ADR 0001, docs/PRODUTO, PRIVACY, SLO/ROLLBACK, release fechada por tag
SemVer com SBOM + atestação (actions por SHA), concurrency nos workflows,
ZAP fail_action, npm ci --ignore-scripts, skip link + foco visível +
movimento reduzido + CSP + lang + safe-area, teclado/lint/format
executáveis, lighthouserc CWV, editorconfig/gitattributes, robots/OG
quando há UI, dicionário de dados quando há dados. Via API: vulnerability
alerts, automated security fixes, private vulnerability reporting, secret
scanning + push protection, code scanning, branch protection
anti-force/delete, topics/homepage/descrição coerentes.
Request-id, /metrics e gzip na API (ESP-05/20); teste de teclado python (ESP-16).
N/A só por superfície inexistente, registrado no relatório do grupo 3.

## 2026-12-22 frente G (ESP-19 release/supply chain + ESP-17 higiene)

- SECURITY.md: tabela de versões suportadas coerente com a versão real
  (1.0.0, tag v1.0.0), canal de reporte e prazo de resposta conferidos, política
  de release imutável registrada (tag nunca reescrita, correção em
  versão nova, SBOM + SHA256SUMS + atestação de proveniência).
- release.yml: removido o fallback com sobrescrita de artefato
  publicado; release existente faz o workflow falhar.
- ESP-17: gate Vulture 2.14 no CI (vulture src tests --min-confidence 80, apos o ruff que ja cobre F401 e F841); baseline 2026-12-22 achou 14 variaveis mortas com 100% de confianca (parametros do handler de redirect em fonte_inmet e lambdas de teste), corrigidas com prefixo de nao uso; o limiar de 80% e a excecao nomeada para achados de 60%, que neste repo sao endpoints FastAPI e API publica registrados por decorador, nao codigo morto.

## Passada ESP-08 a ESP-14 de 2026-12-25 (baseline A175)

HEAD base conferido ao vivo antes da aplicação:
`b977aead5462ab885c6efa20aaf55d8a1a6e8569`. Produto: API de alertas de chuva por CEP, município e UF, com webhook assinado. N/A só por superfície
inexistente nomeada na própria linha; nenhum repositório pulado.

| Disciplina | Veredito | Decisão e evidência |
|---|---|---|
| ESP-08 | N/A | sem aplicativo desktop e sem shell.openExternal; é API HTTP com demo web |
| ESP-09 | N/A | sem firmware, dispositivo ou produto IoT; consome fonte pública de alertas |
| ESP-10 | PASSA | seção de comando de incidente acrescentada em INCIDENT-RESPONSE.md |
| ESP-11 | PASSA | teste novo envia Host e X-Forwarded-Host externos para a raiz e para o OpenAPI e prova que nenhum dos dois aparece no corpo nem nos cabeçalhos, com cache-control no-store; sem link absoluto gerado a partir do Host e sem redefinição de senha |
| ESP-12 | PASSA | linha de base por ajuste registrada nesta seção e conferida contra src/chuvas_alerta/config.py e app.py |
| ESP-13 | PASSA | PRIVACY.md ganhou direitos do art. 18, canal, gratuidade e registro; consulta, assinatura de webhook e log de abuso nomeados |
| ESP-14 | PASSA | tests/test_tabela_decisao_esp14.py executa 8/8 colunas viáveis de filtrar |

Referências: ESP-08 Electron, abertura externa validada só para
protocolo e destino nomeados. ESP-09 ETSI EN 303 645, item 5.2,
política pública de divulgação de vulnerabilidade de IoT. ESP-10
Google SRE Workbook, comando de incidente com papéis nomeados.
ESP-11 OWASP WSTG-INPV-17, injeção no cabeçalho Host. ESP-12 NIST
SSDF PW.9, configuração segura por padrão. ESP-13 LGPD art. 18,
direitos do titular sem custo. ESP-14 ISTQB, item 4.2.3, tabela de
decisão com cobertura medida pelas colunas viáveis.

### Linha de base de configuração segura por padrão (ESP-12)

Conferida contra o código neste HEAD. Ajuste que sair desta linha
exige atualizar esta tabela na mesma passada.

| Ajuste | Valor padrão neste produto | Por que é o padrão seguro |
|---|---|---|
| Ambiente e chave | sem CHUVAS_ENV explícito o padrão é production; em produção a API não sobe sem CHUVAS_API_KEY forte, com pelo menos 32 caracteres e entropia estimada de 128 bits | esquecer a variável nunca expõe escrita |
| Documentação e fonte | docs desligado por padrão fora de dev e fonte real desligada por padrão em CHUVAS_FONTE_REAL | superfície pública mínima até ligar de propósito |
| Limites de uso | rate limit padrão de 120 por minuto e corpo máximo padrão de 65536 bytes, com faixa aceita conferida na subida | abuso e corpo gigante são recusados com teto conhecido |
| Resposta HTTP | cabeçalhos de segurança em toda resposta, inclusive erro, cache-control no-store e CORS só de leitura sem credenciais | resposta não é guardada em cache compartilhado nem lida com credencial de outra origem |
| Webhook | escrita fail-closed sem chave, URL de destino validada contra destino interno e segredo guardado cifrado | assinatura não vira vetor para rede interna |

### Tabela de decisão (ESP-14)

filtrar em src/chuvas_alerta/core/consulta.py: condições alerta vigente, somente_vigentes ligado, severidade mínima atendida e município ou UF correspondente. Colunas viáveis exercidas: 8 de 8 (vigente que passa em tudo, encerrado escondido, encerrado mostrado com somente_vigentes desligado, severidade abaixo do mínimo, município fora, UF fora, severidade inválida recusada e alerta com vigência ilegível ignorado sem derrubar a lista). Cobertura medida: 8/8 colunas executadas em tests/test_tabela_decisao_esp14.py, que também prova a injeção no cabeçalho Host sem reflexo na resposta.

## ESP-15 a ESP-21 (2026-12-27)

- ESP-15 N/A: a API responde dado e a página de demonstração é texto
  e forma. O único `new Image` do repositório vive num script de QA.
  Sem imagem de conteúdo em raster, `srcset` não tem candidato.
- ESP-16 PASSA: a demonstração em `demo/index.html` tem título
  próprio e descritivo, alertas de chuva por CEP, e é a única página
  do projeto. A API em si não tem vista em navegador.
- ESP-17 PASSA: varredura de captura vazia e de `except` com `pass`
  fora de teste. A espera das fontes na QA visual agora registra
  aviso no stderr em vez de engolir o erro, e os dois `except
  EntradaInvalida` do fuzz ganharam a justificativa no lugar: rejeitar
  a entrada torta é o comportamento sob teste.
- ESP-18 PASSA, completado nesta passada: o `.env.example` já listava
  as variáveis `CHUVAS_` do produto e agora lista também as de
  ferramenta de QA e teste, sem valor real e sem segredo.
- ESP-19 PASSA, conferido no conteúdo do workflow próprio
  `dependency-review.yml`: roda em pull request, action por SHA
  completo e `fail-on-severity: high`.
- ESP-20 PASSA: `docs/SLO.md` ganhou o critério de chamar pessoa
  para API muda, webhook falhando repetido e fonte oficial parada
  servindo dado velho como novo, com erro de cliente fora do chamado.
- ESP-21 N/A: o alerta sai de regra sobre aviso oficial e CEP, sem
  modelo treinado. Não há dado de treino nem serviço para cruzar
  esquema.
