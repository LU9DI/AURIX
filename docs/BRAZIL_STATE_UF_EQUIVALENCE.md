# Brazil state/UF equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR administrative texts name a federative unit
two ways: full name (`governo sao paulo`,
`estado minas gerais`, `secretaria rio grande do sul`)
and UF abbreviation (`governo sp`, `estado mg`,
`secretaria rs`). Name and abbreviation share no token,
so the AND set empties against a text written the other
way. Airport-code (city/IATA), CEP, plate and compass
slices do not cover state names/UFs; the mandatory
administrative context below separates the state sense
from the same-named city sense (`sao paulo`,
`rio de janeiro`).

Declared closed table (never extended or snapped),
name <-> UF, accents folded (`são paulo` = `sao paulo`,
`pará` excluded, see below): acre/ac, alagoas/al,
amapa/ap, amazonas/am, bahia/ba, ceara/ce,
distrito federal/df, espirito santo/es, goias/go,
maranhao/ma, mato grosso/mt, mato grosso do sul/ms,
minas gerais/mg, paraiba/pb, parana/pr, pernambuco/pe,
piaui/pi, rio de janeiro/rj, rio grande do norte/rn,
rio grande do sul/rs, rondonia/ro, roraima/rr,
santa catarina/sc, sao paulo/sp, tocantins/to is
EXCLUDED (see below) — 24 units covered.

Excluded outright as ambiguous, never snapped:
para/pa (`para` is a preposition, `pa` collides),
sergipe/se (`se` is a pronoun/conjunction),
tocantins/to (`to` is an English function word).
Demonyms (`paulista`, `mineiro`, `carioca`) are not
this equivalence and are off-table.

Guards (context mandatory, anti-ambiguity):
- An administrative context token is mandatory in the
  query: `estado`, `uf`, `governo`, `secretaria`,
  `assembleia`, `governador`, `tribunal`, `fazenda`.
  Bare `sao paulo` / `sp` untouched (city and other
  senses).
- Refused outright: city/street senses (`cidade`,
  `prefeitura`, `prefeito`, `bairro`, `rua`, `avenida`,
  `municipio`), excluded units (`para`, `pa`,
  `sergipe`, `se`, `tocantins`, `to`), demonyms
  (`paulista`, `mineiro`, `carioca`, `baiano`,
  `gaucho`).
- Exactly one unit per query (two states/ranges
  refused; longest name wins, so `mato grosso do sul`
  is not read as `mato grosso` + leftover); any
  leftover digit term outside the matched span refuses
  the query (CEP/plate/number are not this equivalence).
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `brazil_state_uf_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: 3 of 27 units excluded for
ambiguity; same-named city sense bounded only by
mandatory context + guards + annotation + slot cap,
still a real risk on real corpora; UF tokens that are
also ordinary abbreviations in other domains rely on
the same context bound.

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): name_query (full name + context against
UF texts, n=12), uf_query (UF + context against full
name texts, n=12), correct, nonsense, guard. PASS iff:
each rescue arm Recall@10 delta >= +0.50, sign p < 0.01,
only-baseline == 0; correct/nonsense/guard identical
to baseline; rescue p95 < 80 ms. Synthetic only
(mechanism, not real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
