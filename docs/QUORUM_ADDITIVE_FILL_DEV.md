# Quorum — preenchimento aditivo com baseline (dev fixo, pré-registro)

Pré-registrado ANTES de medir (rodada 34, sobre main 7ce6c6b / PR #198).
Dev fixo = fatias SQuAD 2+3 já gastas (#196–#198), só tuning.
Fatia 4 intacta (reserva, não medida). Default inalterado, nada
promovido: promoção segue bloqueada sem corpus real com manifesto
`consent_basis` por fonte e sem qrels selados
(`sha256_qrels_sealed`), conforme `docs/REAL_CORPUS_PROMOTION_SPEC.md`.

## Contexto (#198)

67 disparos: 4 vitórias, 9 perdas, 54 empates; 8/9 perdas são poda
(candidatos quorum ≤10 exibidos e gold fora). Relaxar margem
n-1 → max(2, n-2) reprovou: Recall@10 0,5590 vs baseline 0,5609
(2.351 vs 2.359 hits). O shadow atual substitui o baseline inteiro
mesmo com 1 candidato.

## Uma alavanca: preenchimento aditivo

Opt-in novo `fill_with_baseline` em `search_quorum` (default
`False`, comportamento atual byte-idêntico; `ContentIndex.search`
intocado). Com `True` e candidatos quorum existentes: candidatos
quorum primeiro, na ordem atual, até `limit`; vagas restantes
preenchidas com o baseline top-`limit`, na ordem do baseline,
sem duplicar `(source, id)`. Sem candidatos quorum, baseline como
hoje. Margem (n-1), ranking e pool inalterados — só a composição
da lista final muda. Por construção o resultado é subconjunto de
quorum-top-`limit` ∪ baseline-top-`limit`: nenhum doc novo entra.

## Limiar congelado antes da medição

Mesmo protocolo do #198: fatias 2+3, elegíveis idênticos, hash
SQuAD conferido, Recall@10, braços baseline / atual (n-1) /
aditivo. Sucesso no dev exige TODOS:

- hits aditivo ≥ hits baseline + 1 (bate o baseline, não só empata);
- hits aditivo > hits atual (bate o shadow que substitui inteiro);
- regressões vs baseline ≤ 4 (corta as 9 atuais ao menos pela metade);
- vitórias vs baseline ≥ 4 (não perde nenhuma vitória atual).

Qualquer item fora = negativo no dev, registrado com o número,
sem tuning adicional nesta rodada e sem queimar a fatia 4.
Mesmo positivo, é só sinal de dev gasto: não promove, não vira
default, não dispensa corpus real/qrels selados.

## Resultado (dev 2+3, 4.206 elegíveis, hash SQuAD conferido)

| braço | Recall@10 | hits | vitórias | regressões |
|---|---|---|---|---|
| baseline | 0,5609 | 2.359 | — | — |
| atual substitui inteiro | 0,5597 | 2.354 | 4 | 9 |
| aditivo (preenche) | 0,5616 | 2.362 | 4 | 1 |

67 disparos (iguais ao atual), 61 consultas preenchidas, 468 vagas
completadas pelo baseline. **Positivo no dev, limiar pré-registrado
cumprido inteiro:** +3 hits vs baseline (≥+1), bate o atual
(2.362 > 2.354), regressões 1 ≤ 4 (recuperou 8 das 9 perdas, as 8
de poda; resta a de 25 candidatos, onde não há vaga), vitórias 4 ≥ 4.
Contraste com relaxar margem (#198, reprovado 0,5590): completar
com baseline corrige a poda sem explodir candidatos.

Limite honesto: +3 hits em 4.206 no dev gasto é sinal fraco, não
prova de qualidade real. Fatia 4 intacta. Promoção segue bloqueada
sem corpus real com `consent_basis` e sem qrels selados; default
inalterado, alavanca só opt-in (`fill_with_baseline=True`).

JSON: `research/retrieval-quality/results-quorum-additive-fill-dev-2026-12-19.json`
Reproduzir: `python research/retrieval-quality/run_quorum_additive_fill.py`
