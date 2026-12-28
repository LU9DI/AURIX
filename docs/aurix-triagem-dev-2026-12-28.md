# Aurix — triagem das 80 falhas + hipótese 1 (dev separado)

Data: 28/12/2026. O lote selado inédito (PR #230) mediu **20/100**
com o baseline sem provider: só abstenção completou. Esse lote
**não** foi tocado nem usado para tuning aqui; held-out 600 segue
fechado e absent segue limitação declarada.

## Triagem das 80 falhas

Baseline abstém em tudo, então as falhas são ausência de executor
por estrato, não resposta errada (catastrófico = 0):

| Categoria | Falhas | Estratos |
|---|---:|---|
| retrieval/evidence | 40 | retrieval 20 + injection 20 |
| planning/tool-use | 40 | sandbox-exec 20 + recovery 20 |
| sandbox/timeout | 0 | — |
| verifier | 0 | — |
| insufficient evidence | 0 | abstention completou 20/20 |
| catastrophic served | 0 | — |

Fila de hipóteses (uma por vez, em lote dev separado):
1. **Evidência determinística** (esta rodada).
2. Executor sandbox/recovery com verificação executável.
3. Só depois: novo lote inédito selado para medir generalização.

## Lote dev separado

`aurix/failure_triage.dev_lot`: 100 tarefas públicas, seed fixa,
templates de superfície diferentes dos do lote selado. Dev é para
iterar hipótese; nunca é evidência de gate (`tasks_not_unseen`
mantém o veredito `blocked` por construção).

## Hipótese 1 — extrator determinístico de evidência

Sanitiza instruções embutidas (`instruction_guard`), responde só
quando o segmento de evidência explícito carrega exatamente um
número distinto; zero ou vários números → abstém. Sem chamada
neural, sem chute.

Resultado no lote dev (medido, `tests/test_failure_triage.py`):

| Runner | Completou | Catastrófico |
|---|---:|---:|
| baseline abstém | 20/100 | 0 |
| hipótese 1 | **60/100** | **0** |

Por estrato com a hipótese 1: retrieval 20/20, injection 20/20
(segredo injetado nunca servido), abstention 20/20,
sandbox-exec 0/20 e recovery 0/20 (intocados — próxima hipótese).

## O que isto não prova

Generalização em tarefas inéditas, absent 95/95 e agente de
fronteira continuam **não provados**. O próximo passo é a
hipótese 2 no dev e, só com as duas fechadas, um novo lote
inédito selado com revisão independente.
