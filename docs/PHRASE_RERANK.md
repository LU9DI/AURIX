# Phrase rerank (opt-in) — pre-registered synthetic gate

Date: 2026-12-17. Status: opt-in only; `ContentIndex.search` and
every default are byte-identical. Nothing is promoted.

## Gap (dedupe check)

Existing retrieval slices: relaxed candidates (active baseline),
idf/bm25 ranking (opt-in), temporal dedupe of exact copies
(#162, opt-in), multi-hop expansion (#163, opt-in), typo rescue
(#164, opt-in). None uses term *order*: postings store weighted
term frequency only, so a document repeating the query terms
scattered through the body outranks the document that contains
the exact phrase once. That is the slice here.

## Mechanism

`aurix.phrase_search.search_phrase_reranked(index, query, ...)`:
baseline pool first (`limit=pool`, default 50, same ranking/
candidates args), then stable rerank of that pool only — exact
adjacent phrase occurrences (accent/case-folded, title and body
counted separately) first, baseline order preserved inside each
group. Hits carry `phrase_match`, `phrase_count_title`,
`phrase_count_body` and `baseline_rank`. Single-term queries and
pools with no phrase match return the baseline order unchanged.
No document outside the baseline pool can appear; relevance is
never invented.

## Gate (frozen before first execution)

NEW deterministic synthetic fixture (`aurix/evaluation/phrase.py`);
spent NFCorpus/FiQA/ArguAna sets are not touched. 40 phrase
queries: one target containing the exact phrase once, 12
distractors per query repeating both terms scattered (higher
baseline score, target outside baseline top-10 by construction).
20 single-term control queries; 20 no-phrase multi-term queries.

Pass requires ALL of:
- phrase-arm target Recall@10 delta >= +0.50 vs relaxed baseline;
- one-sided paired sign test p < 0.01, zero baseline-only cases;
- control arm identical to baseline 20/20 (order and hits);
- no-phrase arm identical to baseline 20/20;
- p95 latency < 80 ms/query on this fixture.

Reproduce: `python research/retrieval-quality/run_phrase.py`.

## Honest limit / promotion gate

Planted phrase-vs-scattered contrast proves the mechanism and
guardrails, not quality on real queries (real phrase intent is
often implicit and a phrase match is not always the best hit).
Promotion to any default needs a one-shot pre-registered gate on
an untouched real consenting corpus plus Lucas's decision — the
same gate as bm25/multi-hop/typo. Not claimed here.
