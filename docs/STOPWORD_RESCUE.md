# Stopword rescue (query em linguagem natural) — opt-in, gate sintético pré-registrado

Gap (dedupe na main pós-#170, b33395c): query natural ("o que é a
vacina para a campanha no posto") carrega stopwords ausentes dos
documentos; o AND esvazia e o fallback relaxado vira OR sobre os
termos de conteúdo, onde repetidor de 1 termo vence documento com
todos os termos de conteúdo. Sinal prévio no holdout gasto
(docs/RANKING_ALTERNATIVES_HOLDOUT.md): stopwords em OR cortaram
candidatos medianos 276→124 e subiram nDCG 0,3165→0,3193 — medido,
nunca virado módulo do produto. Dedupe temporal (#162), multi-hop
(#163), typo (#164, só termo OOV corrigível), frase (#165),
exclude (#166), suplemento thin-AND (#167, AND fino, não vazio),
MMR (#169) e proximidade (#170) não tratam stopword na query.
Coordenação foi eliminada nesse holdout e não é reaberta aqui.

Mecanismo (`aurix.stopword_search.search_stopwords`, opt-in,
default inalterado): lista fechada PT/EN de artigos/preposições/
conjunções/pronomes (negações `sem/não/not/no/nunca` NUNCA
removidas). Resgate estrito, sem regressão por construção:
1. AND original não-vazio → baseline idêntico anotado.
2. AND original vazio, há stopword removível e AND sem stopwords
   não-vazio → esse AND (mesmo ranking), anotado
   `stopword_rescue=True`, `removed_stopwords`, `effective_query`.
3. Qualquer outro caso (sem stopword, só stopwords, AND limpo
   vazio) → baseline relaxado idêntico anotado.
Limitado: termos distintos <= 20, limit 1..100.
`stopword_audit` reporta removidas/efetiva/resgate sem mudar ordem.

## Gate congelado ANTES da 1ª execução (fixture sintética nova)

40 queries naturais (3 termos de conteúdo + 3 stopwords ausentes
dos docs): 12 distratores repetindo 1 termo de conteúdo (score
alto no OR) + 5 alvos com os 3 termos 1× por query; 20 controles
sem stopword; 20 controles só-stopwords/AND-limpo-vazio. Sets
gastos NFCorpus/FiQA/ArguAna intocados, sem corpus real.

- Recall@10 médio dos 5 alvos: delta >= +0,40 vs baseline
- sign test pareado unilateral p < 0,01, 0 casos só-baseline
  (sucesso = >=3 dos 5 alvos no top-10)
- controles sem stopword idênticos ao baseline 20/20
- controles sem resgate possível idênticos ao baseline 20/20
- p95 < 80 ms/query; reproduzir:
  `python research/retrieval-quality/run_stopword_search.py`

Limite honesto: contraste plantado prova mecanismo/guardrails, não
qualidade real nem lista ótima. Promoção a default exige one-shot
pré-registrado em corpus real intocado + decisão de Lucas.
