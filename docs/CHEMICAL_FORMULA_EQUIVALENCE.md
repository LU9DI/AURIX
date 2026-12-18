# Chemical-formula equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR school, lab and safety texts name a common
compound two ways: the name (`formula da agua`,
`composto dioxido de carbono`, `molecula de metano`)
and the formula (`formula h2o`, `composto co2`,
`molecula ch4`). Name and formula share no token, so
the AND set empties against a text written the other
way.

Declared closed table (never extended or snapped):
`agua`/`h2o`, `dioxido de carbono`/`co2`,
`oxigenio`/`o2`, `hidrogenio`/`h2`, `metano`/`ch4`,
`amonia`/`nh3`, `cloreto de sodio`/`nacl`,
`acido sulfurico`/`h2so4`. Deliberately NOT in the
table: other compounds/formulas (`ozonio`/`o3`,
`glicose`/`c6h12o6`, `etanol`, `monoxido de carbono`/
`co`, `h2o2`, `hcl`, `naoh`, ...), refused outright
rather than guessed.

Guards (context mandatory, anti-ambiguity):
- A chemistry context token is mandatory in the query:
  `quimica`, `quimico`, `formula`, `composto`,
  `molecula`, `reacao`, `substancia`, `laboratorio`.
  Bare `agua` / `h2o` untouched (everyday senses:
  drinking water, brand names).
- Refused outright: element/periodic-table senses
  (`elemento`, `simbolo`, `periodica`, `atomico` —
  `oxigenio` the element is `o`, not `o2`), off-table
  compound names/formulas listed above, and everyday
  senses (`beber`, `potavel`, `sal` alone is not in
  the table).
- Exactly one compound per query; any leftover digit
  term outside the matched span refuses the query
  (concentration / quantity are not this equivalence).
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `chemical_formula_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): name_query (name + context against
formula texts, n=8) and formula_query (formula +
context against name texts, n=8), correct, nonsense,
guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0; correct/nonsense/
guard identical to baseline; rescue p95 < 80 ms.
Synthetic only (mechanism, not real-corpus quality);
no holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion = Lucas gate (real consenting
corpus + his decision).
