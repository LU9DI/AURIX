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

## Segunda habilidade (2026-12-12)

`repair-intent-comparison-mismatch` (`run_comparison.py`,
`results-comparison-2026-12-12.json`): docstring declara exatamente uma
intenção de comparação ("at most", "at least", "less than", "greater than
or equal to", "not equal to", ...; frase mais longa vence e o trecho é
mascarado, então "less than or equal to" é uma intenção só) e o único
`return` é uma comparação simples com outro operador — reescreve só o
operador e se abstém em ambiguidade (zero/duas intenções, comparação
encadeada, retorno não-comparação, `is`/`in`, já correto).

Resultado medido, mesmo protocolo: aquisição `acq-at-most` verificada;
transferência **3/5 corrigidas** (at least, less than, greater-or-equal),
**0 regressões**, controle negativo intocado, sem intenção declarada =
abstenção. Baseline 1/5 → 4/5. Mesmos limites: instâncias sintéticas de
módulo único, contagem sob protocolo, não taxa de generalização.
Instâncias derivadas de commits reais continuam em aberto.

## Composição das duas habilidades (2026-12-12)

`repair-intent-composed-mismatch` (`run_composed.py`,
`results-composed-2026-12-12.json`): docstring declara uma intenção
aritmética E uma de comparação, e o único `return` é uma comparação cujo
operando esquerdo é uma operação binária, com os dois operadores
contradizendo as intenções. Nenhuma habilidade sozinha resolve (a de
operador exige `return` binário puro; a de comparação só reescreve o
operador de comparação). Abstém-se se só um operador estiver errado
(trabalho das habilidades individuais), se faltar intenção, ou se já
estiver tudo correto (controle negativo).

Resultado medido, mesmo protocolo: aquisição `acq-sum-at-most`
verificada; transferência **3/5 corrigidas** (product/at-least,
difference/less-than, sum/greater-or-equal), **0 regressões**, controle
totalmente correto intocado, meio-correto = abstenção honesta. Baseline
1/5 → 4/5. Mesmos limites: instâncias sintéticas de módulo único.
Instâncias derivadas de commits reais continuam em aberto.
