# AURIX-IGE-01 — execução em escala mínima (2026-12-11)

Origem: `research/cpu-only-agent/README.md`, passo 2 da ordem especificada —
"Executar AURIX-IGE-01 (PR #19) em escala mínima: uma habilidade verificada,
transferência medida em instâncias inéditas". O PR #19 é só documentação;
nada foi copiado dele. Esta é uma execução independente e mínima do protocolo.

## Protocolo (`aurix/evaluation/ige01.py`)

1. **Aquisição:** a habilidade é aplicada a uma instância cujos testes-oráculo
   falham no original. Só é *verificada* se o transformado passar; baseline
   já verde não verifica nada.
2. **Gate de promoção:** sem verificação na aquisição, as instâncias de
   transferência nem são executadas.
3. **Transferência:** instâncias inéditas com digest distinto da aquisição e
   entre si (replay é recusado por digest, não por confiança), medidas antes
   e depois, incluindo controle negativo (correto = não mexer) e instância
   sem intenção declarada (correto = abster-se).

## Habilidade exercitada

`repair-intent-operator-mismatch`: função cuja docstring declara intenção
aritmética (`sum`/`difference`/`product`) mas cujo único `return` binário usa
outro operador; reescreve só o operador (posição via AST) e se abstém em
qualquer ambiguidade.

## Resultado medido (`results-2026-12-11.json`, `run.py`)

- Aquisição `acq-add`: baseline falhando → corrigida (**verificada**).
- Transferência: **3/5 corrigidas** (sum via `*`, difference via `+`,
  product via `+`), **0 regressões**, controle negativo intocado
  (`not_applied`, segue verde), instância sem intenção declarada não
  aplicada e segue falhando (abstenção honesta, não correção).
- Baseline passava 1/5; com a habilidade, 4/5.

## Limites (não é alegação de generalização)

Uma habilidade determinística e cinco instâncias sintéticas de módulo único:
é uma contagem de transferência sob protocolo, não taxa de generalização
para código arbitrário. Composição de habilidades e aquisição a partir de
tarefas reais continuam em aberto; o próximo passo natural é rodar o mesmo
protocolo com instâncias derivadas de commits reais e mais de uma habilidade.
