# Tire-pressure equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR tire texts state inflation pressure as
`pneu 32 psi`, `pneu 32 libras` (the everyday PT-BR
name for psi), `pneu 2,2 bar` or `pneu 221 kpa`.
Value and/or unit differ, so the AND set empties
against a text written the other way. No queued slice
(nights 1-39) covers tire pressure: night19 is blood
pressure (mmHg pair, different quantity and units),
the unit-conversion slice covers exact-integer
length/mass/volume/time only (no pressure, no
decimals), night39 engine power, night24 wire gauge.
Dedupe grep 2026-12-18 over all night manifests and
queued `aurix/*.py` for `psi|kpa|calibragem|pneu`
found no tire-pressure slice (only night39 listing
`pneu` among candidates it did not choose).

Declared closed table (never extended or snapped):
24 psi ladder values 26, 28, 29, 30, 32, 33, 35, 36,
38, 39, 40, 42, 44, 45, 46, 48, 50, 51, 52, 54, 55,
57, 58, 60. Each maps by the exact factor
1 psi = 6.894757293168 kPa = 0.06894757293168 bar,
bar rounded half-up to one decimal and kPa half-up
to an integer (e.g. 32 psi = 32 libras = 2,2 bar =
221 kPa; 29 psi = 2,0 bar = 200 kPa; 44 psi = 3,0
bar = 303 kPa). Rounded bar and kPa values are
unique across the ladder (checked at design time),
so reverse lookup is exact; `libras` carries the psi
number unchanged. Off-ladder values (`31 psi`,
`2,25 bar`, `220 kpa`, `31 libras`) are refused,
never snapped to a neighbour — note 220 kPa is a
common placard rounding of 32 psi and is still
refused, bounding real recall (see limitations).
Decimal comma and dot both parse for bar; the index
tokenizer splits `2,2` into `2 2`, so rewrites use
that token shape (`2 2 bar`, attached `2 2bar`,
integer `32 psi`/`32psi`, `221 kpa`/`221kpa`,
`32 libras`); a `.0` bar value also rewrites in
integer form (`2 bar`). Decimal psi/kPa/libras
(`32,5 psi`) refused: the ladder is integer there.

Guards (context mandatory, anti-ambiguity):
- A tire context token is mandatory in the query:
  `pneu`, `pneus`, `calibragem`, `calibrar`. Bare
  `32 psi` / `2,2 bar` untouched (`bar` is also a
  venue; `libras` is also mass/currency; `pressao`
  alone is not context — it is also blood pressure).
- Refused outright when present outside the matched
  span: other-sense/other-quantity words (`arterial`,
  `sangue`, `hipertensao`, `restaurante`, `cerveja`,
  `bebida`, `esterlina`, `peso`, `carga`, `torque`,
  `potencia`, `temperatura`, `velocidade`, `aro`,
  `sulco`, `compressor`).
- Exactly one pressure value per query; any leftover
  digit term outside the matched span refuses the
  query; hundredths (`2,25 bar`), leading zeros
  (`032 psi`), zero, spelled numbers and off-table
  units (`mmhg`, `atm`, `kgf`) refused.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `tire_pressure_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: ladder covers common car/moto/
bicycle inflation pressures only; real placards and
manuals often round kPa to the nearest 10 (220 kPa
for 32 psi) or bar to two decimals, which this slice
refuses rather than snaps (except declared `.0`
integer bar form), so recall on real corpora is
bounded; `pneu` context can still false-rescue in
odd corpora (e.g. a tire text quoting a compressor
rating, refused only if the guard word is present),
bounded by mandatory context + empty-AND + slot cap
+ annotation. Synthetic fixture only (mechanism,
not real-corpus quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index
(staging has no repo clone; same
search/vocabulary_report surface; re-check live
ContentIndex API on publication): psi_query (psi +
context against bar texts, n=12), bar_query (bar
decimal + context against psi texts, n=12),
kpa_query (kPa + context against psi texts, n=12),
libras_query (libras + context against bar texts,
n=12), correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
