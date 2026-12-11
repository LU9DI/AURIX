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

## Corte de score mínimo no híbrido (2026-12-11, passo executado)

O corte registrado acima foi implementado como `min_score` opt-in em
`retrieve_memories` (default 0 = comportamento anterior, todo candidato
pontuado volta) e medido em `run_cutoff.py`
(`results-cutoff-2026-12-11.json`): mesmo corpus/casos difíceis, k=3, mais
5 queries negativas sem fato relevante no corpus (o caso de falso positivo
que o corte existe para evitar; sem corte, 15/15 resultados devolvidos são
lixo). Varredura do corte no híbrido hashing:

| min_score | Morfológico R@3/MRR | Sinônimos R@3/MRR | Falsos positivos (negativas) |
|---|---|---|---|
| 0 (sem corte) | 1,0 / 1,0 | 0,4 / 0,2 | 15/15 |
| 0,19 | 1,0 / 1,0 | 0,2 / 0,1 | 2/15 |
| **0,21** | **1,0 / 1,0** | 0 / 0 | **0/15** |
| 0,24 | 0,3 / 0,3 | 0 / 0 | 0/15 |

Leitura honesta: existe uma janela (0,21–0,22) onde o corte elimina todos
os falsos positivos negativos sem perder nenhum acerto morfológico, ao
custo dos 4 hits de sinônimo — que já eram acidentes de substring, não
semântica. O limiar foi ajustado e medido nos mesmos casos sintéticos, e
depende do embedder e do `lexical_weight` (o cosseno mapeado põe pares sem
relação perto de 0,5), por isso **não** virou default universal: quem
injeta um embedder calibra o próprio corte. Próximo passo continua sendo
casos derivados de memórias reais do próprio repo, medidos contra estes
números, antes de qualquer default mudar.

## Casos reais do próprio repo + janela de candidatos (2026-12-11, passo executado)

O passo registrado acima foi executado (`run_real.py`,
`results-real-2026-12-11.json`): corpus de 129 parágrafos verbatim do
`README.md` + `docs/ARCHITECTURE.md` + `docs/SAFETY.md` (90–600 chars, sem
código/tabela/título, deduplicados, ordem de arquivo) como registros de
memória, 21 queries de recall escritas à mão e ancoradas em frase verbatim
única (assert em runtime), k=3, mais as 5 queries negativas do corte.

Achado principal, anterior a qualquer ranking: `candidate_limit` documentado
vai até 500 (`--memory-candidates` 1–500), mas SQLite e Postgres capavam
`search(limit=...)` em 100 silenciosamente — `candidates500` era idêntico a
`candidates100` (14/21, R@3/MRR 0,667 nos dois modos) porque os 29 registros
mais antigos nunca entravam no ranking. Correção: cap dos dois backends
100 → 500, alinhado ao contrato documentado, com teste de regressão
(150 registros, fato mais antigo só alcançável com `candidate_limit=500`).

| Config (k=3, 21 casos) | R@3 | MRR | Falsos positivos (negativas) |
|---|---|---|---|
| Lexical, candidatos 100 | 0,667 | 0,667 | 3/15 |
| Lexical, candidatos 500 (pós-correção) | **1,0** | 0,976 | 3/15 |
| Híbrido hashing, candidatos 100 | 0,667 | 0,667 | 15/15 |
| Híbrido hashing, candidatos 500 | **1,0** | **1,0** | 15/15 |
| Híbrido 500, `min_score=0,21` | **1,0** | **1,0** | **3/15** |
| Híbrido 500, `min_score=0,30` | 1,0 | 1,0 | 3/15 |

Leitura honesta: o gargalo aqui era a janela de candidatos, não o ranking —
com a janela corrigida, lexical e híbrido acham 21/21 (queries com termos
compartilhados, escritas contra fatos conhecidos; não é recall de usuário
real nem paráfrase sem tokens). O corte 0,21 calibrado no sintético
generalizou neste conjunto sem perder acerto e cortou falsos positivos de
15/15 para 3/15 — mas não para 0/15 como no sintético, então continua
opt-in, sem virar default. Próximo passo natural: queries sem tokens
compartilhados sobre este mesmo corpus real (o regime onde o lexical é cego
e o hashing só resolve morfologia), antes de qualquer default mudar.
