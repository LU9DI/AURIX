# Quorum fallback (AND vazio) — opt-in, gate sintético pré-registrado

Gap (dedupe na main pós-#170; stopword rescue #171 em voo): quando o
AND esvazia, o fallback relaxado vira OR puro — explosão de
candidatos onde repetidor de 1 termo (score alto) vence documento
com quase todos os termos. Fatias existentes não cobrem: suplemento
thin-AND (#167) só age com AND não-vazio e fino (AND vazio ele
devolve o relaxado intacto); stopword (#171) só quando remover
stopword restaura AND não-vazio; frase (#165)/proximidade
(#170)/MMR (#169) só reordenam o pool do baseline; typo (#164) só
termo OOV corrigível; exclude (#166) só remove chaves. Coordenação
como multiplicador de score dentro do OR foi eliminada no holdout
gasto e NÃO é reaberta: aqui é filtro de candidatos opt-in com
retorno ao baseline, sem tocar ranking/default.

Mecanismo (`aurix.quorum_search.search_quorum`, opt-in, default
inalterado): só com AND vazio e >=3 termos presentes, candidatos
das buscas por termo (pool <=100/termo) precisam casar
>= n_presentes-1 termos distintos (quórum configurável
`min_matched`, 2..n-1); ordena por termos casados desc, score
somado desc, (source,id). Se o conjunto do quórum é vazio, ou
AND não-vazio, ou <3 presentes → baseline relaxado idêntico
anotado `quorum_applied=False`. Sem regressão de resultado vazio
por construção. Limitado: termos distintos <=20, limit 1..100.
`quorum_audit` reporta presentes/quórum/contagens sem mudar ordem.
Limite honesto do pool: parcial abaixo do top-100 em todo termo é
perdido; audit expõe `pool_per_term`.

## Gate congelado ANTES da 1ª execução (fixture sintética nova)

40 queries (3 termos presentes + 1 ausente, AND vazio): 12
distratores repetindo 1 termo (score alto no OR) + 5 alvos com
2 dos 3 termos 1× por query; 20 controles AND não-vazio; 20
controles quórum-vazio (3 presentes, nenhum doc com >=2). Sets
gastos NFCorpus/FiQA/ArguAna intocados, sem corpus real.

- Recall@10 médio dos 5 alvos: delta >= +0,40 vs baseline
- sign test pareado unilateral p < 0,01, 0 casos só-baseline
  (sucesso = >=3 dos 5 alvos no top-10)
- controles AND não-vazio idênticos ao baseline 20/20
- controles quórum-vazio idênticos ao baseline 20/20
- p95 < 80 ms/query; reproduzir:
  `python research/retrieval-quality/run_quorum_search.py`

Limite honesto: contraste plantado prova mecanismo/guardrails, não
qualidade real. Promoção a default exige one-shot pré-registrado
em corpus real intocado + decisão de Lucas.
