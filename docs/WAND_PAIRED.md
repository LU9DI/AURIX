# Paired WAND vs full OR accumulation (opt-in shadow, 2026-12-17)

#179 measured WAND on one extreme synthetic case (10 shared docs
at score 30 vs 30,000 single-term docs at 1: 10 evaluated,
30,000 entries pruned). This slice is the paired check on real
`ContentIndex` postings: `aurix/evaluation/wand_paired.py` scores
the **same** capped OR postings per query — majority-term cap,
duplicate query terms and `exclude` exactly as
`_relaxed_fallback` under the `current` ranking — by full OR
accumulation and by WAND, interleaved AB/BA over repeated timed
runs, and reports top-k identity, documents evaluated/pruned,
posting entries pruned and median latency per arm. Postings are
rebuilt read-only from the public `entries()`; tests cross-check
the full arm against `search` itself (an OOV term forces the
relaxed fallback), including majority cap, duplicates, exclude
and all-majority queries, so replication drift fails loudly.

**Tie-break adapter (new constraint from #180):** `search` now
breaks equal scores by canonical `(source, id)`, never ingestion
sequence. WAND orders by its `seq` argument, so the harness
assigns `seq` as the canonical `(source, id)` rank — the adapter
any wiring must use. Feeding ingestion sequence diverges from
`search` on equal scores; a test pins both orders.

## Measured (deterministic synthetic, local)

`synthetic_paired_corpus()`: 6,000 docs, 120-term Zipf-weighted
vocabulary, 2 title + 18 body tokens/doc, 48 seeded 3-term
queries, limit 10, 9 interleaved repeats (medians):

| metric | full OR | WAND |
|---|---|---|
| top-k identical | 48/48 queries | 48/48 queries |
| docs evaluated (total) | 102,905 | 98,138 |
| docs pruned | — | 4,767 (4.6% of union) |
| entries pruned | — | 4,767 of 109,985 |
| median latency (sum of per-query medians) | 52.6 ms | 210.0 ms |
| ordered-postings build (sum, separate) | — | 185.3 ms |

Median per-query speedup **0.24×**: on this corpus WAND is exact
but *slower*. The per-term maxima are large (title hits score
10/token), so upper bounds rarely fall below the k-th score and
pruning is weak, while the Python document-at-a-time loop pays
per evaluated document what dict accumulation pays per entry.
The #179 win is real but skew-conditional; flat scores prune
nothing at all (pinned: 200 tied docs, 200 evaluated, identical
result). Latencies are single-machine indicative; identity and
evaluated/pruned counts are deterministic.

## Limits

`current` ranking only — idf/bm25 need per-document
contributions supplied to WAND (#179). This validates the
relaxed-fallback accumulation, not the AND path, temporal
dedupe or promotion. Nothing is wired into `search`; default
byte-identical, no promotion, no spent holdout
(NFCorpus/FiQA/ArguAna/SQuAD) touched. Conclusion so far:
correctness of WAND against the real fallback is now paired and
pinned, but a wiring would need a corpus where measured pruning
beats the loop overhead (or a faster implementation) plus the
pre-registered untouched-corpus gate and Lucas's decision.
