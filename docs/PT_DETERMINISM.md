# PT determinism gate (2026-12-17)

Reproduced non-determinism: with equal scores, `ContentIndex.search`
tied by ingestion sequence (`_seq`), and `entries()` /
`export_manifest()` / `export_frames()` / `save_to()` emitted
ingestion order — the same PT entry set ingested in another order
returned different bytes (e.g. identical "Navegação segura" docs
`b-doc,a-doc` vs `a-doc,b-doc`). NFC/NFD, case and accents already
folded identically (`_tokens`: NFKD, strip combining marks, lower),
including PT stopwords (`é->e`, `são->sao`, `você->voce`,
`também->tambem`; negation `não->nao` is never removed).

Fix (minimal, scores/ranking/default mode unchanged): equal-score
ties break by canonical `(source, id)` in the AND and relaxed-OR
paths for every ranking, and `entries()` emits canonical
`(source, id)` order, so exports/frames/saves of the same entry set
are byte-identical for every ingestion order. Only equal-score
order changes versus the old ingestion-order tie-break; result
sets and scores are untouched, nothing is promoted. Pre-change
save files (digest over ingestion-order entries) still load: the
checksum accepts the canonical digest or the digest of the stored
list as-is, binding the exact stored content either way.

Gate: `tests/test_pt_determinism.py` pins byte-identical snapshots
(search x rankings x candidate modes, stopword/additive, phrase,
proximity, vocabulary, suggestions, entries, sources) across all
120 ingestion permutations of a synthetic PT set, NFC/NFD/case/
accent equivalence, export/save byte identity, old-save loading,
replace/remove tie neutrality and `PYTHONHASHSEED` independence.

Documented exception: opt-in `dedupe="temporal"` representative is
the most recently ingested copy — recency is its semantics, so a
different ingestion order is a different recency fact, not
non-determinism. Group rank and suppressed count stay invariant.
Stored title/body bytes are returned as registered (an NFD title
stays NFD); only matching/scoring/order canonicalise. No spent
holdout (NFCorpus/FiQA/ArguAna/SQuAD) was touched; no corpus,
promotion or default-ranking decision is implied.
