# Top-k limitado exato + sequência de ingestão O(1) (2026-12-17)

Gargalo de latência/memória dedupado contra #163–#176 (nenhuma
variante de ranking/candidatos nova, nenhum holdout gasto tocado,
nenhuma promoção — comportamento observável idêntico):

1. `ContentIndex.search` sem dedupe ordenava **todos** os
   candidatos e materializava um dict por candidato para depois
   fatiar `limit <= 100`. Agora a seleção é `heapq.nsmallest`
   limitada ao `limit` (O(candidatos·log limit)), no caminho AND
   e no fallback relaxado OR, nos três rankings. Com
   `dedupe="temporal"` a lista completa segue sendo produzida,
   pois slots liberados são preenchidos de candidatos mais
   profundos.
2. Cada `register`/`replace` fazia `max(_seq.values())` — varredura
   O(n) por entrada, ingestão em massa O(n²). Agora há um contador
   monotônico `_next_seq` (copiado em `_absorb`/import); a ordem
   relativa de ingestão é a mesma da regra antiga, inclusive após
   remover a entrada mais nova ou substituir uma antiga.

Limite honesto: pontuar continua visitando todos os candidatos
AND e acumulando toda a união OR (um documento pode casar vários
termos) — o que cai é ordenação/materialização e a varredura de
sequência, não a acumulação. Sem claim de qualidade: hits, scores
e desempate são byte-idênticos, pinados em
`tests/test_content_index_topk.py` contra o caminho de lista
completa (`top=None`) em rankings × candidatos × exclude ×
empates, mais refill do dedupe e ordem após remove/replace/import.

## Medição sintética local (mesma máquina, mediana de 20 buscas)

Corpus gerado: `alpha beta gamma token{i%97}` + repetições;
busca AND `alpha beta` e relaxada `alpha ausente`, `limit=10`.

| entradas | ingestão antes → depois | AND antes → depois | relaxado antes → depois |
|---|---|---|---|
| 2.000 | 0,065 s → 0,036 s | 3,10 ms → 1,82 ms | 1,64 ms → 0,73 ms |
| 4.000 | 0,198 s → 0,067 s | 7,52 ms → 3,53 ms | 4,05 ms → 1,52 ms |
| 8.000 | 0,678 s → 0,138 s | 17,75 ms → 9,71 ms | 7,86 ms → 3,41 ms |
| 20.000 | — → 0,368 s | — → 32,06 ms | — → 8,61 ms |

Ingestão deixa de crescer quadraticamente (≈4,9× mais rápida em
8 mil, e a razão cresce com n); busca ≈1,8–2,3× mais rápida neste
fixture onde quase todo documento é candidato. Números de um
fixture sintético local, não de corpus real nem de produção.
