# SLO e recuperação: chuvas-alerta-api ☔

- **Objetivo:** demonstração/serviço disponível e íntegro; orçamento
  de erro mensal de 1% das verificações de uptime (quando há uptime).
- **Detecção:** workflow de uptime/console do CI; falha abre alerta e
  só fecha com recuperação verificada, nunca por silêncio.
- **Recuperação:** rollback pela release anterior (docs/ROLLBACK.md);
  dado local do usuário não é tocado pela recuperação.
- **Revisão:** SLO e orçamento revistos a cada rotação de especialistas.

## Quando chamar uma pessoa (ESP-20, 2026-12-27)

Alerta de chuva atrasado não serve para nada, então o critério é
este: chama uma pessoa se a sonda confirmar a API sem responder em
duas passadas, se o despacho de webhook falhar de forma repetida ou
se a fonte oficial parar de alimentar os avisos com a API servindo
dado velho como se fosse novo. Cada caso é urgente pelo tempo da
chuva, tem ação nomeada no RUNBOOK, restaurar, reprocessar a fila ou
trocar a fonte, e mostra impacto em quem espera o aviso por CEP.
Erro isolado de cliente, como CEP inválido, nunca chama pessoa.
