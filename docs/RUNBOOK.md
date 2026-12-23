# Runbook de operação: chuvas-alerta-api

Procedimento de operação derivado do README, dos workflows em
`.github/workflows/` e de `docs/ROLLBACK.md` e `docs/SLO.md` deste
repositório. Sem endpoint, contato ou etapa inventados: o que não
existe aqui não está neste roteiro.

## Escopo

API de alertas de chuva (INMET e Defesa Civil) por CEP, município e UF, com webhook assinado por HMAC e proteção anti-SSRF e anti-replay. O dataset versionado é exemplo rotulado, conforme o aviso de honestidade de dados do README.

## Subida local

- CLI: `PYTHONPATH=src python -m chuvas_alerta cep 30130-010`.
- API local: `PYTHONPATH=src python -m chuvas_alerta servidor`, em
  `127.0.0.1:8000`; ou `docker compose up --build` com o
  `docker-compose.yml` da raiz.
- Segredo de webhook se gera fora do repositório, por exemplo com
  `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`, e
  entra só por variável de ambiente.

## Publicação

- Push na `main` dispara `.github/workflows/pages.yml`, publicando o
  explorador estático em https://manoelvictord.github.io/chuvas-alerta-api/ .
- Release sai por tag, pelo workflow `release.yml`. A API é
  auto-hospedada; atrás de proxy, ajuste `CHUVAS_RATE_LIMIT_PER_MINUTE`
  conforme o README.

## Saúde e verificação

- `uptime.yml` roda de hora em hora contra a demonstração publicada.
- Saúde da API auto-hospedada: processo respondendo em `127.0.0.1:8000`,
  respostas em pt-BR no formato OpenAPI documentado e severidade sempre
  acompanhada de texto, nunca só de cor.

## Incidente

- Alerta errado ou webhook falhando: confira primeiro a fonte (INMET e Defesa Civil, citadas no README) e a assinatura HMAC; nunca invente alerta para preencher lacuna de coleta.
- Registre o que foi observado, o commit em produção e o horário
  antes de corrigir; correção entra pelo fluxo normal, com CI verde,
  nunca por edição direta no artefato publicado.
- Vulnerabilidade ou segredo exposto nunca vai para issue pública:
  siga o canal privado de `SECURITY.md` e o roteiro de
  `INCIDENT-RESPONSE.md` quando ele existir na raiz.

## Rollback

- Identifique a última release ou tag boa em GitHub Releases.
- Restaure o artefato dela (no Pages, redeploy do commit da tag; em
  serviço ou binário, a imagem ou o instalador da release), sem tocar
  dado do usuário, conforme `docs/ROLLBACK.md`.
- Verifique depois da restauração: página ou serviço abrindo, console
  limpo e suíte verde no commit restaurado.
- Registre causa e correção no `CHANGELOG.md` antes de nova release.

## Contatos e papéis

- Mantenedor: conta `ManoelVictorD` no GitHub, dona deste repositório.
- Dúvida de uso e bug: templates de issue do repositório, sem dado
  pessoal nem segredo, conforme `SUPPORT.md`.
- Segurança: somente o relato privado descrito em `SECURITY.md`.
- Não há plantão, telefone nem e-mail de suporte publicados neste
  repositório; não prometa prazo de resposta que não esteja em
  `SUPPORT.md` ou `docs/SLO.md`.
