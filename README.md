# chuvas-alerta-api ☔

API livre de **alertas de chuva** (INMET + Defesa Civil) por **CEP, município
e UF**: severidade, vigência, histórico e **webhook de assinatura** com
assinatura HMAC e proteção anti-SSRF/replay. Respostas em pt-BR, OpenAPI
documentado.

> ⚠️ **Honestidade de dados:** os alertas do dataset versionado são
> **fictícios, de exemplo** — toda resposta com eles traz
> `fonte: "exemplo"`, `dados_de_exemplo: true` e um aviso. Alerta de exemplo
> **nunca** é apresentado como real. Com `CHUVAS_FONTE_REAL=true` e rede, a
> API busca os avisos oficiais do INMET; se a fonte não responder, volta ao
> exemplo rotulado. **Alerta oficial de verdade:** INMET
> (avisos.inmet.gov.br) e Defesa Civil — SMS com seu CEP para **40199**,
> emergência **199**.

**Demonstração:** https://manoelvictord.github.io/chuvas-alerta-api/
(explorador da API com consulta simulada no navegador sobre o dataset)

## Endpoints

| Método e rota | O que faz |
|---|---|
| `GET /v1/alertas?uf=MG&severidade_minima=perigo` | Alertas vigentes, filtráveis |
| `GET /v1/alertas/cep/{cep}` | Alertas do município do CEP (`30130-010` ou `30130010`) |
| `GET /v1/alertas/municipio/{nome}?uf=MG` | Alertas por nome (sem acento também) |
| `GET /v1/historico?limite=50` | Vigentes + encerrados |
| `GET /v1/municipios` · `GET /v1/severidades` | Cobertura e escala de severidade |
| `POST /v1/webhooks/assinaturas` | Assina CEP/UF → webhook (segredo mostrado 1 vez) |
| `DELETE /v1/webhooks/assinaturas/{id}` | Cancela a assinatura |
| `POST /v1/webhooks/teste/{id}` | Monta payload de teste assinado |
| `GET /openapi.json` · `GET /docs` · `GET /health` | OpenAPI, Swagger UI, saúde |

Severidades (escala do INMET): `perigo_potencial` (amarelo), `perigo`
(laranja), `grande_perigo` (vermelho).

Exemplo de resposta (resumida):

```json
{
  "fonte": "exemplo",
  "dados_de_exemplo": true,
  "quantidade": 1,
  "cep": "30130010",
  "municipio": {"nome": "Belo Horizonte", "uf": "MG", "codigo_ibge": "3106200"},
  "alertas": [{"id": "exemplo-001", "severidade": "perigo", "situacao": "vigente"}]
}
```

## Webhook

Cada entrega leva:

- `X-Chuvas-Assinatura: t=<unix>,v1=<HMAC-SHA256 de "<timestamp>.<corpo>">`
- `X-Chuvas-Evento: <id único>` (anti-replay junto da janela de 5 minutos)

O destino é validado contra SSRF: só HTTPS público, porta 443, sem
credenciais na URL, e o host não pode resolver para IP privado/loopback/
link-local (inclui o endereço de metadados de nuvem). O verificador de
referência está em `src/chuvas_alerta/core/webhook.py`
(`VerificadorWebhook`).

## Como rodar

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m chuvas_alerta cep 30130-010     # CLI (exemplo)
PYTHONPATH=src python -m chuvas_alerta servidor          # API em 127.0.0.1:8000
# ou com Docker:
docker compose up --build
```

Configuração por ambiente (ver `.env.example`): `CHUVAS_API_KEY` (obrigatória
em `CHUVAS_ENV=prod` — fail-closed), `CHUVAS_FONTE_REAL=true` para buscar o
INMET, `CHUVAS_RATE_LIMIT_PER_MINUTE`, `CHUVAS_DOCS`.

## Arquitetura

```
src/chuvas_alerta/
  app.py            API FastAPI (rate limit, headers, validação, OpenAPI)
  cli.py            CLI (cep, municipio, uf, exemplos, ufs, servidor)
  config.py         ambiente (fail-closed em prod)
  core/dados.py     dataset de EXEMPLO versionado + municípios/faixas de CEP
  core/consulta.py  CEP/UF/município, severidade, vigência, histórico
  core/webhook.py   anti-SSRF, HMAC, anti-replay
  core/fonte_inmet.py  cliente real da fonte oficial (allowlist de host)
data/alertas-exemplo.json   dataset de exemplo versionado (rotulado)
demo/               explorador estático (GitHub Pages, console silencioso)
```

Detalhes em [docs/architecture.md](docs/architecture.md),
[THREAT-MODEL.md](THREAT-MODEL.md) e [SECURITY.md](SECURITY.md).

## Testes e CI

56 testes (consulta, API, webhook/SSRF/replay, fonte, CLI, demo, adversário)
+ fuzzing em CEP/payload de webhook (Atheris). CI bloqueante: testes, ruff,
pip-audit, Gitleaks, TruffleHog, Semgrep, CodeQL (security-extended), Trivy
(fs + imagem), ZAP no site, Scorecard, Socket.dev, dependency-review,
pre-commit, console silencioso (A39) e uptime horário. Actions fixadas por
SHA com `actions.lock` (transitivas incluídas).

## Fontes (consultadas em 13/12/2026)

- INMET — avisos meteorológicos: https://avisos.inmet.gov.br/ e portal
  https://portal.inmet.gov.br/ (escala amarelo/laranja/vermelho e textos de
  recomendação seguem o padrão dos avisos oficiais).
- INMET — API pública de avisos ativos (cliente real, host na allowlist):
  https://apiprevmet3.inmet.gov.br/avisos/ativos
- Defesa Civil Nacional — alertas por SMS/WhatsApp/Telegram (CEP → 40199):
  https://www.gov.br/mdr/pt-br/assuntos/protecao-e-defesa-civil/alertas-de-desastres-1
- Defesa Civil — perguntas frequentes sobre alertas:
  https://www.gov.br/mdr/pt-br/acesso-a-informacao/perguntas-frequentes/perguntas-frequentes-defesa-civil/alertas

## Licença

MIT — ver [LICENSE](LICENSE). Projeto independente, sem vínculo com INMET ou
Defesa Civil. Em emergência, ligue **199** (Defesa Civil) ou **193**
(Bombeiros).

**Canary token (A49):** a criação do token web foi tentada 1x em 13/12/2026
(POST ao gerador do canarytokens.org), mas a requisição estourou o timeout
sem resposta — evidência no log de construção. Procedimento de um passo para
plantar: gerar token do tipo "Web bug/URL" em canarytokens.org com o e-mail
do mantenedor e colar a URL https resultante nesta seção. Nunca acessar a
URL plantada.
