# Airport-code equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR travel texts name an airport two ways: the
name (`aeroporto guarulhos`, `voo congonhas`,
`embarque galeao`) and the IATA code (`aeroporto gru`,
`voo cgh`, `embarque gig`). Name and code share no
token, so the AND set empties against a text written
the other way.

Declared closed table (never extended or snapped):
`guarulhos`/`gru`, `congonhas`/`cgh`, `galeao`/`gig`,
`santos dumont`/`sdu`, `confins`/`cnf`,
`viracopos`/`vcp`, `curitiba`/`cwb`,
`florianopolis`/`fln`. Deliberately NOT in the table:
other airports/codes (`brasilia`/`bsb`,
`fortaleza`/`for`, `recife`/`rec`, `salvador`/`ssa`,
`manaus`/`mao`, `belem`/`bel`, `porto alegre`/`poa`,
...), refused outright rather than guessed — several
excluded codes collide with ordinary words (`for`,
`mao` = hand, `rec` = recording).

Guards (context mandatory, anti-ambiguity):
- A travel context token is mandatory in the query:
  `aeroporto`, `voo`, `embarque`, `desembarque`,
  `terminal`, `passagem`, `destino`, `origem`.
  Bare `guarulhos` / `gru` untouched (city and other
  senses).
- Refused outright: off-table airport names/codes
  listed above, and city/tourism senses (`praia`,
  `turismo`, `hotel`, `cidade` — the query is about
  the place, not the airport).
- Exactly one airport per query; any leftover digit
  term outside the matched span refuses the query
  (flight number / date are not this equivalence).
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `airport_code_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): name_query (name + context against
code texts, n=8) and code_query (code + context
against name texts, n=8), correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0; correct/nonsense/
guard identical to baseline; rescue p95 < 80 ms.
Synthetic only (mechanism, not real-corpus quality);
no holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion = Lucas gate (real consenting
corpus + his decision).
