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
