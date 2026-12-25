# Plano de resposta a incidente — chuvas-alerta-api

> Documento curto (baseline A26/A64): quem age, como conter, prazo, como
> comunicar e como registrar. Vale para vulnerabilidade no código, segredo
> vazado, dependência comprometida ou site fora do ar. Exercício tabletop
> simulado registrado em 13/12/2026 (fechamento da auditoria integral);
> próximo exercício trimestral até 2027-03-13.

## 1. Quem age

- **Responsável:** Manoel Victor Duarte (mantenedor do repositório).
- **Canal de reporte:** ver `SECURITY.md` (reporte privado; nunca issue
  pública para vulnerabilidade). Voz/vídeo/rosto não autenticam pedido
  sensível (deepfake — baseline A63): confirmar por canal conhecido.

## 2. Como conter (por tipo)

| Cenário | Contenção imediata |
|---|---|
| Segredo commitado | Revogar/rotacionar **antes** de apagar do histórico; verificar secret scanning + Gitleaks + TruffleHog |
| Dependência vulnerável/maliciosa | Fixar versão corrigida ou remover; match no CISA KEV = correção imediata (A60) |
| Action de CI comprometida | Voltar ao SHA anterior no `actions.lock`; revisar runs afetados; rotacionar segredos se houve exfiltração |
| Site/Pages comprometido ou fora do ar | Reverter o deploy (commit anterior), conferir CSP/security.txt e o console silencioso (A39) |
| Conta GitHub suspeita | Revogar tokens/sessões, revisar acessos e commits recentes, ativar passkey |

## 3. Prazos

- **Crítico (exploração ativa ou segredo vazado):** contenção em até 24 h.
- **Alto:** correção em até 7 dias. **Médio/baixo:** próximo ciclo, com
  registro no THREAT-MODEL.

## 4. Como comunicar

- Usuários: issue/Release notes no GitHub com o que houve, o que foi feito
  e o que cada um deve fazer. Se houver dado pessoal envolvido, avaliar
  comunicação à ANPD e aos titulares conforme a LGPD (ver THREAT-MODEL).

## 5. Como registrar

- Post-mortem curto (o que houve, causa raiz, correção, teste de regressão
  que impede a volta — A69, lição para a baseline) e THREAT-MODEL atualizado
  na mesma passada (baseline viva). MTTD/MTTR registrados quando houver
  incidente real ou simulado (A64).

## Comando de incidente (ESP-10, 2026-12-25)

Nesta API, incidente é alerta de chuva errado chegando a quem
assina: severidade trocada, município confundido, vigência vencida
entregue como atual, webhook disparado para destino indevido ou
assinatura HMAC aceita sem conferir. Quem consome por CEP, município
ou UF pode decidir sair de casa com base nisso.

Os sinais vêm do uptime da demo, de relato pelo e-mail do
`SECURITY.md` e de erro repetido nas respostas da API. Declara-se
incidente diante de um único alerta confirmado divergente da fonte
do INMET ou da Defesa Civil, de webhook entregue a endereço que
não assinou, ou de segredo de assinatura exposto. Não há limiar de
volume: um alerta falso de severidade alta já comanda a resposta.

Papéis nomeados, um por vez com Manoel Victor Duarte:

1. Comandante: decide desligar o webhook, congelar o dataset ou
   tirar a API do ar, conforme o risco de quem recebe o alerta.
2. Operações: corrige em `src/chuvas_alerta/`, confere a
   configuração que falha fechada em `config.py`, roda a suíte
   Python e o teste de injeção no cabeçalho Host.
3. Comunicação: avisa assinantes e o repositório sobre qual
   alerta saiu errado, em que janela, e o que conferir na fonte
   oficial enquanto durar a correção.

Contenção concreta da stack: revogar primeiro o segredo HMAC se
ele vazar, recusar destino de webhook que tente alcançar rede
interna e voltar o dataset versionado ao último estado conferido.
A reversão do código é commit novo sobre o anterior, nunca
reescrita de histórico, e a imagem do `Dockerfile` volta à última
versão boa se a correção quebrar a subida.

A nota viva fica na issue do incidente, com hora de abertura,
alerta confirmado na fonte, decisão, próxima ação e hora da
próxima atualização. Encerra com resposta da API conferida contra
a fonte, webhook de teste assinado corretamente e CI verde.
