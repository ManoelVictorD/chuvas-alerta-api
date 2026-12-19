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

## Captura de tela

![Captura de tela da interface do projeto](tests/visual-baselines/desktop.png)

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
| `POST /v1/webhooks/teste/{id}` | Enfileira entrega de teste assinada no despachante |
| `GET /openapi.json` · `GET /docs` · `GET /health` | OpenAPI, documentação local (sem CDN; desligada fora de dev por padrão), saúde |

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

A entrega é feita pelo despachante embutido (`core/despachante.py`): fila
limitada, worker, retry com backoff exponencial e teto de tentativas
(4xx definitivo não repete), assinatura HMAC refeita a cada tentativa e
`X-Chuvas-Evento` estável para o receptor deduplicar. Alerta real novo
(na renovação do cache da fonte) gera evento `alerta.novo` para cada
assinatura que casa UF/CEP e severidade mínima. Limite honesto: fila e
assinaturas são em memória — restart perde eventos enfileirados.
Em `dev` o despacho vem desligado (ligue com `CHUVAS_WEBHOOK_DESPACHO=true`);
fora de dev vem ligado.

O destino é validado contra SSRF: só HTTPS público, porta 443, sem
credenciais na URL, e o host não pode resolver para endereço não global
(privado, loopback, link-local, CGNAT 100.64.0.0/10, metadados de nuvem,
formas que embutem IPv4) — e revalidado a cada entrega, com a conexão
fixada no IP validado (SNI/certificado para o host original, sem
redirect), fechando DNS rebinding entre validar e conectar. O segredo de cada assinatura é devolvido uma
vez, guardado cifrado no servidor e é ele que assina cada entrega e o
payload de teste. Assinatura tem dono (a chave que criou), quota de 50
por chave e expira em 30 dias. O verificador de referência está em
`src/chuvas_alerta/core/webhook.py` (`VerificadorWebhook`).

Leitura é pública com CORS aberto (`GET`, sem credenciais) — frontend de
terceiros pode consumir. A chave `X-API-Key` protege só a escrita de
webhook. Sem `CHUVAS_API_KEY`, a escrita fica desligada (503), salvo
`CHUVAS_ENV=dev` explícito com cliente em loopback; `prod`/`production`
sem chave nem sobe (fail-closed) — e chave fraca também não: em produção
`CHUVAS_API_KEY` (e `CHUVAS_WEBHOOK_SECRET`, se definido) exigem pelo
menos 32 caracteres aleatórios, sem espaços. Gere com
`python3 -c "import secrets; print(secrets.token_urlsafe(32))"`.

## Como rodar

```bash
pip install --require-hashes -r requirements.txt
PYTHONPATH=src python -m chuvas_alerta cep 30130-010     # CLI (exemplo)
PYTHONPATH=src python -m chuvas_alerta servidor          # API em 127.0.0.1:8000
# ou com Docker:
docker compose up --build
```

Configuração por ambiente (ver `.env.example`): `CHUVAS_API_KEY`
(obrigatória em `CHUVAS_ENV=prod`/`production` — fail-closed; sem
`CHUVAS_ENV` o padrão é production), `CHUVAS_WEBHOOK_SECRET` (chave de
cifra dos segredos de webhook em repouso), `CHUVAS_FONTE_REAL=true` para
buscar o INMET, `CHUVAS_RATE_LIMIT_PER_MINUTE`, `CHUVAS_DOCS` (padrão:
ligado só em dev), `CHUVAS_WEBHOOK_DESPACHO` (padrão: ligado fora de dev).
Toda resposta de alertas traz `idade_segundos`, `stale` e `degradado`:
dado real em cache após falha da fonte é sinalizado com a idade real
(o carimbo nunca é renovado em falha) e vira `degradado` acima do teto
de idade; sem dado real, volta o exemplo rotulado.

Cobertura: CEP e busca por nome cobrem os 10 municípios do dataset de
exemplo, com a faixa de CEP da capital (não da região metropolitana —
CEP de município vizinho responde fora da cobertura, nunca atribuído à
capital errada). O filtro por UF usa o prefixo IBGE e cobre qualquer
município da fonte real. Atrás de proxy, o rate limit é por IP do proxy
(`X-Forwarded-For` é ignorado contra spoof): ajuste
`CHUVAS_RATE_LIMIT_PER_MINUTE` se publicar atrás de um.

## Arquitetura

```
src/chuvas_alerta/
  app.py            API FastAPI (rate limit, headers, validação, OpenAPI)
  cli.py            CLI (cep, municipio, uf, exemplos, ufs, servidor)
  config.py         ambiente (fail-closed em prod)
  core/dados.py     dataset de EXEMPLO versionado + municípios/faixas de CEP
  core/consulta.py  CEP/UF/município, severidade, vigência, histórico
  core/webhook.py   anti-SSRF, HMAC, anti-replay
  core/despachante.py  fila + retry + entrega HTTPS com IP fixado
  core/cache.py     cache single-flight fora do lock, idade/stale
  core/fonte_inmet.py  cliente real da fonte oficial (allowlist de host)
data/alertas-exemplo.json   dataset de exemplo versionado (rotulado)
demo/               explorador estático (GitHub Pages, console silencioso)
```

Detalhes em [docs/architecture.md](docs/architecture.md),
[THREAT-MODEL.md](THREAT-MODEL.md) e [SECURITY.md](SECURITY.md).

## Testes e CI

88 testes (consulta, API, webhook/SSRF/replay, fonte, CLI, demo, adversário
e regressões da auditoria quíntupla de 13/12/2026)
+ fuzzing em CEP/payload de webhook (Atheris). CI bloqueante: testes, ruff,
pip-audit, Gitleaks, TruffleHog, Semgrep, CodeQL (security-extended), Trivy
(fs + imagem), ZAP no site, Scorecard, Socket.dev, dependency-review,
pre-commit, console silencioso (A39) e uptime horário. Actions fixadas por
SHA com `actions.lock` (transitivas incluídas).

## Próximos passos / Roadmap

- Persistência das assinaturas (banco) mantendo dono/TTL/quota atuais.
- Persistência da fila do despachante (hoje em memória, como as assinaturas).
- Base completa de municípios (CEP → IBGE) para cobertura nacional por
  CEP/nome, não só por UF.
- Renovação programada do dataset de exemplo.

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

- **Canary token (A49):** tripwire de detecção — https://canarytokens.com/static/traffic/feedback/fokarhrx6vyit9vld2z4rmmcf/post.jsp — se alguém acessar essa URL, um alerta vai para o e-mail de monitoramento do mantenedor. Tipo URL, nunca credencial; a URL nunca é acessada por nós.

Matriz de camadas de testes (baseline A65): [docs/MATRIZ-TESTES.md](docs/MATRIZ-TESTES.md).

## Como usar

```bash
python3 -m pip install -r requirements.txt  # quando houver
```

Testes: rode a suíte do repositório antes de qualquer mudança (comando no `package.json`/CI). Contribuição: veja `CONTRIBUTING.md`.
