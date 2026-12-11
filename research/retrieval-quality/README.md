# Qualidade de retrieval medida (2026-12-11)

Origem: README Roadmap item 5 ("memória persistente + qualidade de retrieval
medida") e `docs/ARCHITECTURE.md` (vector search só após benchmark justificar).
Harness: `aurix/evaluation/retrieval_quality.py` (precision@k, recall@k, MRR,
hit@k sobre casos rotulados). Baseline medido aqui: ranker lexical
`retrieve_memories` sem embedder, 10 fatos sintéticos, 10 queries rotuladas,
k=3 — ver `results-2026-12-11.json`.

Limite honesto: casos sintéticos fáceis, rotulados por construção; medem o
harness e o baseline lexical, não qualidade em produção. Qualquer mudança
vetorial/híbrida futura deve bater estes números em casos mais difíceis
(paráfrases sem tokens compartilhados) antes de entrar.

## Casos difíceis + embedder hashing local (2026-12-11, passo executado)

O passo registrado acima foi executado (`run_hard.py`,
`results-hard-2026-12-11.json`): mesmo corpus de 10 fatos, k=3, 20 queries
em dois subconjuntos sem nenhum token exato compartilhado com o fato
relevante (conferido e registrado no JSON) — variantes morfológicas
(`expiring record purging` → fato do ttl) e paráfrases com sinônimos
(`stored notes removed once stale`). Candidato medido sob o mesmo
protocolo: híbrido com `HashingEmbedder` (`aurix/memory/hash_embedder.py`),
hashing com sinal de tokens + n-gramas de caractere (3–5), determinístico
(blake2b), CPU pura, sem modelo/tokens/GPU, peso lexical padrão 0,65.

| Subconjunto | Lexical R@3 / MRR / hit@3 | Híbrido hashing R@3 / MRR / hit@3 |
|---|---|---|
| Morfológico (10) | 0 / 0 / 0 | **1,0 / 1,0 / 1,0** (10/10 em rank 1) |
| Sinônimos (10) | 0 / 0 / 0 | 0,4 / 0,2 / 0,4 |

Leitura honesta: o lexical de token exato é cego aos dois subconjuntos
(0/20). O hashing resolve morfologia neste conjunto pequeno porque
n-gramas compartilham radicais — é similaridade de string, não semântica:
nos sinônimos, 4/10 hits vêm de acidentes de substring, não de
compreensão, e paráfrase de verdade continua exigindo um embedder
semântico local atrás do mesmo protocolo. O híbrido também devolve todo
candidato pontuado (sem corte de relevância), então P@3 fica no teto de
1/3 com um fato relevante por query. Não é alegação de qualidade em
produção: 10 fatos sintéticos rotulados por construção. Próximo passo
natural: casos derivados de memórias reais do próprio repo e um corte de
score mínimo no modo híbrido, medidos contra estes números.
