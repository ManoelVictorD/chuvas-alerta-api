# Arquitetura — chuvas-alerta-api

## Fluxo de consulta
1. `app.py` valida entrada (CEP/UF/severidade), aplica rate limit e headers.
2. `obter_alertas()`: com `CHUVAS_FONTE_REAL=true`, busca a fonte oficial
   (cache de 5 min); qualquer falha cai para o dataset de exemplo rotulado.
3. `core/consulta.py` filtra por município/UF/severidade/vigência e ordena
   por severidade; a resposta sempre declara `fonte` e `dados_de_exemplo`.

## Fonte real
`core/fonte_inmet.py` só aceita host oficial (`apiprevmet3.inmet.gov.br`,
`avisos.inmet.gov.br`) em https/443 sem credenciais e sem seguir redirect,
timeout de 8 s, teto de 2 MB e parsing defensivo com validação de tipos e
datas (sem fuso assume -03:00; item inválido é descartado): formato
inesperado vira `FonteIndisponivel`, nunca alerta inventado nem 500.

## Webhook
Assinatura guarda URL validada e normalizada (anti-SSRF em
`core/webhook.py`), filtro (CEP/UF + severidade mínima), dono, expiração
(30 dias) e o segredo cifrado com a chave do servidor. A entrega leva
`X-Chuvas-Assinatura` (HMAC de `timestamp.corpo`) e `X-Chuvas-Evento`
(id anti-replay). O endpoint de teste monta o payload assinado; a entrega
HTTP fica com o despachante do hospedeiro, que deve reconferir o DNS na
conexão e não seguir redirects para hosts privados.

## Demo
`demo/` é estática (Pages): o explorador roda a mesma lógica de filtro no
navegador sobre `demo-data.json` (cópia do dataset de exemplo), sem rede
externa e com console silencioso verificado em CI (A39).
