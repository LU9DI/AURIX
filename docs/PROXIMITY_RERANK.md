# Proximity rerank (janela mínima) — opt-in, pre-registered synthetic gate

Gap (dedupe ao vivo na main pós-#169, 63d3c1e): postings guardam só
TF ponderado, sem posições. Frase exata (#165) só promove adjacência
na ordem da query; documento com os termos próximos mas não-frase
(ordem trocada, palavra interveniente) perde para documento com os
termos repetidos e espalhados pelo corpo inteiro. Dedupe temporal
(#162), multi-hop (#163), typo (#164), exclude (#166), suplemento
thin-AND (#167) e MMR (#169) não tratam proximidade posicional.

Mecanismo (`aurix.proximity_rerank.search_proximity`, opt-in): pool
do baseline relaxado (default inalterado, nenhum candidato novo);
span mínimo (janela de tokens, título e corpo separados) cobrindo
todos os termos distintos da query; hits com `span <= window`
(default 8) primeiro, span crescente, ordem baseline dentro do
grupo; demais em ordem baseline. Sem match de proximidade (ou query
de 1 termo) = ordem baseline idêntica anotada. Hits anotados
`baseline_rank`, `proximity_span`, `proximity_match`,
`proximity_field`. `proximity_audit` reporta contagens/spans do
top-k baseline vs proximidade. Limitado: pool <= 100, termos
distintos <= 20, window 2..50.

## Gate congelado ANTES da 1ª execução (fixture sintética nova)

40 queries (3 termos): 12 distratores espalhados de score alto
(termos repetidos, span >> window) + 5 alvos próximos não-frase
(span 5, ordem trocada) por query; 20 queries controle só com
distratores espalhados. Sets gastos NFCorpus/FiQA/ArguAna intocados,
sem corpus real.

- Recall@10 médio dos 5 alvos: delta >= +0,40 vs baseline
- sign test pareado unilateral p < 0,01, 0 casos só-baseline
  (query conta sucesso se >=3 dos 5 alvos no top-10)
- window=2 (sem match possível na fixture) idêntico ao baseline 40/40
- controle espalhado idêntico ao baseline 20/20
- p95 < 80 ms/query; reproduzir:
  `python research/retrieval-quality/run_proximity_rerank.py`

Limite honesto: contraste plantado prova mecanismo/guardrails, não
qualidade real nem window ótimo. Promoção a default exige one-shot
pré-registrado em corpus real intocado + decisão de Lucas.
