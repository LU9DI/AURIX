# Foreign currency name/code equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR finance texts name a foreign currency two
ways: full name (`cotacao dolar americano`,
`cambio libra esterlina`, `moeda iene japones`) and
ISO 4217 code (`cotacao usd`, `cambio gbp`,
`moeda jpy`). Name and code share no token, so the
AND set empties against a text written the other way.
The merged/queued BRL currency slice (night10) covers
only reais/centavos and explicitly refuses foreign
currency (`US$`, bare `$`, dolares/euros), so this
equivalence is uncovered; acronym expansion (#187)
must still be re-checked against live main before
publication in case its table already maps these codes.

Declared closed table (never extended or snapped),
name <-> ISO code, accents folded (`dólar` = `dolar`,
`iene japonês` = `iene japones`): dolar americano/usd,
dolar canadense/cad, dolar australiano/aud, euro/eur,
libra esterlina/gbp, iene japones + iene/jpy,
franco suico/chf, peso argentino/ars,
peso mexicano/mxn, yuan chines/cny, coroa sueca/sek,
coroa dinamarquesa/dkk — 12 currencies covered.
`iene` alone is admitted (unambiguous in PT-BR);
`euro` alone is admitted only under the mandatory
finance context below.

Excluded outright as ambiguous, never snapped: bare
`dolar` (americano/canadense/australiano/...), bare
`peso` (argentino/mexicano/chileno/... and the weight
sense), bare `libra` (pound weight, zodiac sign),
bare `franco` (surname/adjective), bare `coroa`
(crown/dental sense), bare `yuan` (also a name),
off-table currencies (rublo russo, peso chileno,
dolar neozelandes, ...). Currency symbols (`$`,
`€`, `£`, `US$`) are not tokens and are not covered.

Guards (context mandatory, anti-ambiguity):
- A finance context token is mandatory in the query:
  `cambio`, `cotacao`, `moeda`, `conversao`, `forex`.
  Bare `euro` / `usd` untouched (other senses).
- Refused outright when present outside the matched
  span: ambiguous bare names (`dolar`, `peso`,
  `libra`, `franco`, `coroa`, `yuan`), BRL pair terms
  (`real`, `reais`, `brl` — pair conversion queries
  belong to the BRL slice, not this one), weight/
  zodiac/sport senses (`balanca`, `quilo`, `kg`,
  `signo`, `horoscopo`, `eurocopa`, `campeonato`).
- Exactly one currency per query (two currencies /
  pair quotes refused; longest name wins, so
  `iene japones` is not read as `iene` + leftover);
  any leftover digit term outside the matched span
  refuses the query (amounts/rates are not this
  equivalence).
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `foreign_currency_code_equivalence` +
  `transformed_query`, only when AND is empty.
  Default byte-identical.

Honest limitations: only 12 currencies covered;
pair queries (`usd brl`, `dolar americano em reais`)
and amounts are refused, which excludes a common
real query shape; `euro` under finance context can
still mean a euro-denominated instrument rather than
the currency itself — bounded by mandatory context +
guards + annotation + slot cap, still a real risk on
real corpora; ISO codes that double as ordinary
abbreviations in other domains rely on the same
context bound.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): name_query (full name + context against
code texts, n=12), code_query (code + context against
full-name texts, n=12), correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
