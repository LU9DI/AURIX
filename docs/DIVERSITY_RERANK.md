# Diversity rerank (MMR) — opt-in, pre-registered synthetic gate

Gap (dedupe ao vivo na main pós-#168): dedupe temporal (#162) só
colapsa cópias de fingerprint exato; multi-hop (#163), typo (#164),
frase (#165), exclude (#166) e suplemento thin-AND (#167) não
tratam quase-duplicatas não-exatas lotando o top-10 e expulsando
documentos relevantes distintos já gerados como candidatos.

Mecanismo (`aurix.diversity_rerank.search_diverse`, opt-in):
pool do baseline relaxado (default inalterado), seleção greedy MMR
`lambda*score_norm - (1-lambda)*max_jaccard_tokens_vs_selecionados`.
Top-1 do baseline sempre preservado; `lambda=1` = ordem baseline
idêntica; hits anotados `baseline_rank`, `mmr_score`,
`max_similarity_to_selected`. `diversity_audit` reporta
similaridade média pareada do top-10 baseline vs diverso.
Limitado: pool <= 100, limit <= 100.

## Gate congelado ANTES da 1ª execução (fixture sintética nova)

40 queries: 12 quase-duplicatas de score alto + 5 relevantes
distintos por query; sets gastos NFCorpus/FiQA/ArguAna intocados.

- Recall@10 médio dos 5 distintos: delta >= +0,40 vs baseline
- sign test pareado unilateral p < 0,01, 0 casos só-baseline
  (query conta sucesso se >=3 dos 5 distintos no top-10)
- top-1 preservado 40/40; lambda=1 idêntico ao baseline 40/40
- p95 < 80 ms/query; reproduzir:
  `python research/retrieval-quality/run_diversity_rerank.py`

Limite honesto: contraste plantado prova mecanismo/guardrails, não
qualidade real nem lambda ótimo. Promoção a default exige one-shot
pré-registrado em corpus real intocado + decisão de Lucas.
