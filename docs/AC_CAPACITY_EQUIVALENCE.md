# AC capacity equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR air-conditioning listings and guides state
cooling capacity as `ar condicionado 12000 btus` /
`split 12 mil btus`, while technical sheets state the
same capacity as `split 1 tr` (tonelada de
refrigeração) or `split 3024 kcal/h`. Value and system
differ, so the AND set empties against a text written
the other way. No queued slice (nights 3,5,6,8-42)
covers AC capacity: dedupe grep 2026-12-18 over all
`aurix-night*/MANIFEST*.md` for
`btu|ar.condicionado|tonelada|refrigerac|polegada|
dioptria` found nothing; closest neighbours are
distinct (potência cv/kW/hp is engine power, banda
larga is link speed, temperatura is degrees). Live
GitHub main was NOT re-checked this run; re-dedupe
against live main is mandatory before publication.

Declared closed table (never extended or snapped):
12 rows, BTU/h <-> TR (= BTU/12000) <-> kcal/h
(= BTU x 0,252, exact integer in every row):
6000 = 0,5 TR = 1512; 9000 = 0,75 = 2268;
12000 = 1 = 3024; 15000 = 1,25 = 3780;
18000 = 1,5 = 4536; 21000 = 1,75 = 5292;
24000 = 2 = 6048; 27000 = 2,25 = 6804;
30000 = 2,5 = 7560; 36000 = 3 = 9072;
48000 = 4 = 12096; 60000 = 5 = 15120.
Every value is unique per system, so reverse lookup
is exact. Accepted shapes: `12000 btus`, `12000 btu`,
`12000btus`, `12 mil btus`, `12 000 btus` (tokenizer
splits `12.000`), `1 tr`, `1,5 tr`, `1 5tr`,
`1 tonelada de refrigeracao`, `3024 kcal`,
`3024 kcal h` (tokenizer splits `kcal/h`). Decimal
comma and dot both parse for TR; rewrites use index
token shapes (`1 5 tr`, `12 mil btus`, `3024 kcal h`).
Off-table values (`7000 btus`, `10000 btus`,
`22000 btus`, `1,2 tr`, `3000 kcal`) are refused,
never snapped to a neighbour size. kW is refused
(other slices own power units; AC kW is also often
electrical input, not cooling capacity).

Guards (context mandatory, anti-ambiguity):
- An AC context token is mandatory in the query:
  `condicionado`, `split`, `multisplit`, `cassete`,
  `vrf`. Bare `12000 btus` / `1 tr` untouched, and
  `ar` alone is NOT context (generic air). No bare /
  implicit capacity form: `split 12000` (could be
  price or model) is refused.
- Refused outright when present outside the matched
  span: heating/other appliances whose BTU means
  something else (`aquecedor`, `aquecimento`,
  `forno`, `fogao`, `geladeira`, `freezer`,
  `churrasqueira`, `lareira`, `piscina`,
  `climatizador`, `ventilador`, `quente`), weight
  sense (`peso`, `carga`, `caminhao`), power units
  (`kw`, `watts`, `potencia`), `temperatura`,
  `preco`, `reais`, `modelo`, `ano`, `voltagem`,
  `volts`. A bare `tonelada` without `refrigeracao`
  never matches (weight sense).
- Exactly one capacity per query; any leftover digit
  term or leftover system token (`btu`/`btus`/`tr`/
  `kcal`/`tonelada(s)`/`refrigeracao`/`mil`) outside
  the matched span refuses the query; leading zeros
  (`012000`), zero and spelled numbers refused.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `ac_capacity_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: nominal BTU sizes are marketing
classes — real delivered capacity varies by model and
some `12000 btus` units are rated 11500/12500 in the
sheet; the table equates nominal classes only, which
is what listings search by. Heating-mode BTU (ciclo
quente) can differ and is refused via `quente`.
Synthetic fixture only (mechanism, not real-corpus
quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index
(staging has no repo clone; same
search/vocabulary_report surface; re-check live
ContentIndex API on publication): btu_query
(`N btus` + context against TR texts, n=12),
tr_query (TR + context against `N btus` texts, n=12),
kcal_query (`kcal/h` + context against `N btus`
texts, n=12), mil_query (`N mil btus` + context
against TR texts, n=12), correct, nonsense, guard.
Repeaters share only the context token (boosted) so
partial match cannot identify targets.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
