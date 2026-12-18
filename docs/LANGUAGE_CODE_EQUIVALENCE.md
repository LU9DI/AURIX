# Language name/code equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR texts name a language two ways: full name
(`idioma portugues`, `legenda ingles`, `traducao japones`)
and ISO 639-1 code (`idioma pt`, `legenda en`,
`traducao ja`). Name and code share no token, so the
AND set empties against a text written the other way.
No queued slice (nights 1–37) covers language name <->
code: night37 covers foreign currency name <-> ISO 4217
code (finance context), night34 airport codes, night36
Brazil state/UF, night6 informal abbreviations, and
#187 acronym expansion must still be re-checked against
live main before publication in case its table already
maps these codes.

Declared closed table (never extended or snapped),
name <-> ISO 639-1 code, accents folded (`português` =
`portugues`, `alemão` = `alemao`, `árabe` = `arabe`):
portugues/pt, ingles/en, espanhol/es, frances/fr,
alemao/de, italiano/it, japones/ja, chines/zh,
russo/ru, arabe/ar, coreano/ko, hindi/hi — 12
languages covered. Regional variants (`pt-br`,
`en-us`, `portugues brasileiro`) are NOT covered and
are refused, never snapped to the base language.

Excluded outright as ambiguous/off-table, never
snapped: off-table languages and codes (`sueco`/`sv`,
`polones`/`pl`, `holandes`/`nl`, `grego`/`el`,
`turco`/`tr`, ...), variant/synonym qualifiers
(`brasileiro`, `europeu`, `americano`, `britanico`,
`mandarim`, `cantones`, `castelhano`), and the
nationality/culture senses of the same adjectives
(`ingles` = an English person, `frances` = French
cuisine, ...), which the mandatory context and guards
below bound but cannot fully erase.

Guards (context mandatory, anti-ambiguity):
- A language context token is mandatory in the query:
  `idioma`, `lingua`, `traducao`, `legenda`,
  `dublagem`. Bare `portugues` / `pt` untouched.
- Refused outright when present outside the matched
  span: variant/synonym qualifiers (`brasileiro`,
  `brasil`, `europeu`, `americano`, `britanico`,
  `canadense`, `mandarim`, `cantones`, `castelhano`)
  and nationality/culture senses (`nacionalidade`,
  `pais`, `cultura`, `culinaria`, `comida`,
  `restaurante`, `povo`, `homem`, `mulher`).
- Exactly one language per query (two languages /
  translation-pair queries refused); any leftover
  digit term outside the matched span refuses the
  query (versions/levels are not this equivalence).
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `language_code_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: only 12 languages covered;
translation-pair queries (`traducao portugues ingles`,
`pt en`) and regional variants (`pt-br`, the most
common real shape for Brazilian Portuguese) are
refused, excluding common real query shapes; codes
that collide with ordinary words (`de` = PT
preposition, `ar` = air, `it`/`en` in other languages,
`pt` = abbreviation for ponto) rely on the mandatory
context + empty-AND + slot-cap bound, still a real
risk on real corpora; `curso`/`aula` language queries
are not context and stay untouched. Synthetic fixture
only (mechanism, not real-corpus quality).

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
