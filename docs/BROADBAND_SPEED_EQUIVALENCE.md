# Broadband-speed equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR broadband plans are sold colloquially as
`internet 500 mega` / `fibra 1 giga`, while technical
listings write `500 mbps` / `1000 mbps` / `1 gbps`. The
speed tokens share nothing (`mega` vs `mbps`; `1 giga`
vs `1000 mega`), so the AND set empties against a
listing written the other way.

Declared convention (closed ladder, never snapped):
Mbps values 50, 100, 150, 200, 250, 300, 350, 400, 450,
500, 600, 700, 800, 900, 1000, 2000. Below 1000 the
forms are `N mega` / `N megas` / `N mbps` / `N megabits`;
1000 is `1 giga` / `1000 mega(s)` / `1 gbps` /
`1000 mbps`; 2000 is `2 giga(s)` / `2000 mega(s)` /
`2 gbps` / `2000 mbps`. This is the BR retail
convention (mega = megabits per second in plan
marketing), not a byte quantity: `500 mb` / `500 gb`
are bytes and are never parsed. Promotion needs
Lucas's decision on the convention plus a real
consenting corpus.

Guards (context mandatory, anti-ambiguity):
- A context token is mandatory in the query:
  `internet`, `fibra`, `banda`, `velocidade`,
  `download`, `upload`, `wifi`, `plano`. Bare
  `500 mega` untouched.
- Storage/data contexts refused (`arquivo`,
  `armazenamento`, `memoria`, `ram`, `ssd`, `hd`,
  `pendrive`, `cartao`, `dados`, `franquia`, `movel`,
  `celular`, `chip`, `byte(s)`): there mega/giga are
  byte quantities or data allowances, not speed.
- Off-ladder refused, never snapped: `123 mega`,
  `3 giga`; spelled numbers (`quinhentos mega`),
  decimals (`1,5 giga`) and ranges refused.
- Exactly one speed per query; leftover digit terms
  refused.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `broadband_speed_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): mega_query and mbps_query (n=8 each,
distinct contexts/values), giga_query (n=7,
`1/2 giga` against `1000/2000 mega|mbps` listings),
correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0; correct/nonsense/
guard identical to baseline; rescue p95 < 80 ms.
Synthetic only (mechanism, not real-corpus quality);
no holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion = Lucas gate.
