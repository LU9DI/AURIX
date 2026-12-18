# Clothing-size equivalence (opt-in/shadow) — pre-registration

Gap: `blusa m` and `blusa 40` name the same declared
conventional BR women's clothing size with no shared size
token, so the AND set empties against a listing written
the other way.

Declared convention (closed table, never snapped):
PP=36, P=38, M=40, G=42, GG=44, XG=46, XGG=48.
This is a common BR retail convention, not metrology:
brands vary, men's and kids' tables differ, plus-size
lines shift. Promotion needs Lucas's decision on the
convention plus a real consenting corpus.

Guards (context mandatory, anti-ambiguity):
- Size parsed only immediately after a whitelisted
  garment noun (`blusa`, `saia`, `vestido`, `calca`,
  `short`, `legging`, `bermuda`, `macacao`, + plurals),
  optionally via `tamanho`/`tam` (`blusa tamanho m`,
  `blusa tam 40`). Bare `tamanho m` / `40` untouched.
- Footwear context refused (`tenis`, `sapato`,
  `sandalia`, `calcado`, `bota`, `chinelo`, `sapatilha`):
  38 there is a shoe size, not clothing.
- `masculino`/`homem`, `infantil`/`crianca`/`bebe`,
  `plus`, `gestante` refused: different tables.
- Off-table refused, never snapped: odd numbers, 34,
  50+, `xxg`, spelled `media`/`pequena`/`grande`.
- Exactly one size per query; leftover digit terms
  refused; decimals/ranges refused.
- Nothing wired into `ContentIndex.search`; working AND
  query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `clothing_size_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report surface;
re-check live ContentIndex API on publication):
letter_query and numeric_query (n=7 each, one per table
value, distinct garments), correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0; correct/nonsense/
guard identical to baseline; rescue p95 < 80 ms.
Synthetic only (mechanism, not real-corpus quality);
no holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion = Lucas gate.
