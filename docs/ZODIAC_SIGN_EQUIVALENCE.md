# Zodiac sign equivalence (opt-in/shadow, night70)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
(NFCorpus, FiQA, ArguAna, SQuAD shadow) are never reused;
this gate is synthetic only.

## Equivalence (PT-BR <-> EN)

Western zodiac signs are named differently in Brazilian
and English material for 9 of the 12 signs. This slice
maps one naming to the other, both directions, single
token to single token:

- `horoscopo touro` <-> `horoscopo taurus`
- `horoscopo gemeos` <-> `horoscopo gemini`
- `horoscopo leao` <-> `horoscopo leo`
- `horoscopo virgem` <-> `horoscopo virgo`
- `horoscopo escorpiao` <-> `horoscopo scorpio`
- `horoscopo sagitario` <-> `horoscopo sagittarius`
- `horoscopo capricornio` <-> `horoscopo capricorn`
- `horoscopo aquario` <-> `horoscopo aquarius`
- `horoscopo peixes` <-> `horoscopo pisces`

Naming only: no astrological claim, no date ranges, no
compatibility or prediction semantics are modelled.

## Closed declared table (no snap)

Only these 9 pairs exist: touro/taurus, gemeos/gemini,
leao/leo, virgem/virgo, escorpiao/scorpio,
sagitario/sagittarius, capricornio/capricorn,
aquario/aquarius, peixes/pisces. The other 3 western
signs fold to the identical token in both languages
(aries, cancer, libra) and are deliberately excluded:
no equivalence is needed and they refuse here, so a
query naming one (alone or beside a table sign) is
never transformed. Declared variants accepted, mapping
to the canonical singular of the other side: PT plurals
touros, leoes, virgens, escorpioes, sagitarios,
capricornios, aquarios (gemeos/peixes are already the
canonical form). Off-table signs are refused, never
snapped: ofiuco/ophiuchus (the proposed 13th sign) and
the Chinese-zodiac animals (rato/rat, tigre/tiger,
coelho/rabbit, dragao/dragon, serpente/snake,
cavalo/horse, cabra/goat, macaco/monkey, galo/rooster,
cachorro/dog, porco/pig) — a different system, guarded
out via chines/chinese/lunar context tokens.

## Mandatory context and refusals

An astrology context token outside the sign token is
mandatory (closed list, 13 tokens): horoscopo,
astrologia, zodiaco, signo, signos, horoscope,
astrology, zodiac, astrologo, astrologer, astral,
ascendente, ascendant. Bare `touro` / `taurus` is
refused. Exactly one sign token is required: two signs,
or a PT and an EN sign together, refuse. Any digit
refuses (birth dates / year predictions not modelled).

Guard senses refused: fazenda, rodeio, boi (touro as
bull), safari, zoologico (leao as lion), receita,
pesca, pescaria (peixes as food/fishing), vidro,
filtro (aquario as fish tank), irmaos (gemeos as
twins), maria, religiao (virgem religious sense),
veneno, picada (escorpiao as scorpion), doenca,
tumor, oncologia (cancer disease sense), balanca,
quilo, peso (libra weight sense), chines, chinese,
lunar (Chinese zodiac), ofiuco, ophiuchus (off-table
13th sign), aries, cancer, libra (identical-token
signs, excluded above). Accents and case are folded
(`leão` = `leao`, `horóscopo` = `horoscopo`).

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `zodiac_sign_equivalence` and
`transformed_query`. Non-empty AND results are returned
exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only PT-form
documents, one only EN-form documents, one document per
table pair plus distractors; queries in the opposite
naming (3 phrasings per pair per direction, n=27 per
direction). A tiny standalone AND index stands in for the
real index (no clone; pytest absent in this VM, declared,
nothing installed; tests run via a manual harness). This
measures mechanism, not a real corpus.

PASS requires all of:
- Recall@10 with rescue >= 0.95 in each direction, and
  strictly above the AND-only baseline in each direction;
- only-baseline successes = 0 (rescue never loses a hit
  the baseline had, on the gated queries);
- controls identical baseline vs rescue: correct-form
  queries, nonsense queries, guard/refusal queries
  (100% identical result lists);
- rescue p95 latency < 5 ms on the fixture.

## Limitations

9 declared pairs only; aries/cancer/libra, ofiuco and
Chinese-zodiac signs under-fire by design (guarded
out). Plural variants are accepted but output is
canonical singular, so a plural-form corpus is not
matched by the rescue query. Context tokens are not
translated (only the sign token is), so a corpus using
only the other language's context wording is not
matched. Synthetic fixture proves mechanism, not
retrieval quality on real data.
