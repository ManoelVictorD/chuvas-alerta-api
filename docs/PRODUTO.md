# Produto — chuvas-alerta-api ☔



## Persona
Quem sente a dor que este projeto resolve, no contexto de uso real
descrito no README. Sem persona inventada além do uso documentado.

## Métrica de sucesso
A tarefa principal conclui sem erro e sem vazamento: suíte verde,
console limpo, demonstração abrindo e fluxo principal executável de
ponta a ponta por um usuário novo seguindo o "Como usar".

## Critérios de aceite
- Fluxo principal funciona como documentado, com estados de erro claros.
- Nenhum dado sai do dispositivo/serviço sem necessidade declarada
  (ver PRIVACY.md quando aplicável).
- Acessível por teclado, com foco visível e movimento reduzido.
- Regressão coberta por teste automatizado no CI.

## Árvore de oportunidade e solução (OST, baseline A131)

North Star registrada nesta passada a partir da métrica de sucesso
existente, como definição registrada e sem telemetria afirmada:
consultas e assinaturas que entregam alerta vigente do lugar certo,
com fonte e vigência declaradas, sem exemplo disfarçado de real.

Resultado buscado: quem constrói aplicativo, painel de prefeitura ou
automação de condomínio recebe o alerta de chuva do CEP certo a tempo
de agir, sabendo sempre se o dado é oficial ou de exemplo.

Oportunidades, da dor documentada:

- Aviso oficial vive em página para leitura humana, sem rota simples
  por CEP, município e severidade para outro sistema consumir.
- Integrar na mão exige raspar página que muda de formato e tratar
  acento, código IBGE e escala de severidade sozinho.
- Consultar de tempos em tempos desperdiça chamada e atrasa o aviso;
  quem precisa reagir quer ser chamado quando o alerta nasce.
- Alerta de exemplo apresentado como real destrói a confiança e pode
  disparar decisão errada em dia de chuva de verdade.

Soluções comparadas:

| Solução | Veredito | Motivo |
|---|---|---|
| API livre por CEP, município e UF, com webhook assinado por HMAC e exemplo sempre rotulado (adotada) | Adotada | Entrega o dado no formato de sistema e empurra o alerta novo sem polling |
| Página de avisos para leitura humana, sem API | Descartada | Já é o que a fonte oficial oferece; não resolve a integração |
| Robô que republica aviso em rede social | Descartada | Avisa todo mundo igual, sem recorte por CEP nem garantia de entrega a sistema |
| Fila e assinaturas persistentes fora da memória | Adiada | Restart hoje perde evento enfileirado; persistência entra quando houver uso real que justifique operar banco |

Teste de suposição da próxima evolução: antes de persistir fila e
assinaturas, medir com integradores reais se o webhook é o caminho
usado ou se a consulta periódica basta. Hipótese declarada antes de
medir: pelo menos metade das integrações ativas assina webhook em vez
de consultar em intervalo fixo. Abaixo disso, a evolução prioritária
vira melhorar a consulta, não a fila.

## Classificação de Kano (baseline A158)

Origem declarada: hipótese fundamentada no uso documentado no README,
sem amostra de integradores e sem nenhum coeficiente de satisfação ou
de insatisfação inventado. Coeficiente só entra quando o par de
perguntas funcional e disfuncional for aplicado a amostra real.

| Funcionalidade | Classe | Justificativa |
|---|---|---|
| Alerta com severidade, vigência e fonte declaradas em toda resposta | Obrigatória | Sem fonte e vigência, o consumidor não sabe se pode agir |
| Exemplo sempre rotulado, nunca apresentado como alerta real | Obrigatória | Confundir exemplo com oficial é o erro que este produto existe para evitar |
| Consulta por CEP e por município, com e sem acento | Obrigatória | É a pergunta que o integrador faz: chove perigo no meu lugar |
| Webhook com assinatura HMAC, anti-replay e retry com backoff | Desempenho | Quanto mais confiável a entrega, menos alerta novo se perde |
| Proteção anti-SSRF no destino do webhook | Desempenho | Sem ela, a assinatura vira ferramenta de ataque contra rede interna |
| Histórico de vigentes e encerrados | Atrativa | Permite auditar o que foi avisado e montar série sem guardar tudo do lado de fora |
| Explorador da API no navegador sobre o dataset | Atrativa | Deixa testar a resposta antes de escrever código |
| Cobertura e escala de severidade como rotas próprias | Indiferente para a maioria | Documenta bem, mas quase ninguém chama em produção |
| Cadastro obrigatório com conta para leitura pública | Reversa | Leitura de alerta público não pode depender de conta; atrito sem ganho |
| Envio de alerta por SMS ou e-mail pela própria API | Indiferente para quem integra | Quem integra já tem canal próprio; o canal oficial de SMS é o 40199 da Defesa Civil |

Regra de lançamento: funcionalidade obrigatória incompleta reprova o
lançamento. Indiferente ou reversa não entra sem justificativa
registrada neste documento.
