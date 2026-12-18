# Engine-power unit equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR vehicle texts state engine power in cv
(`potencia 100 cv`), kW (`potencia 73,5 kw`) or hp
(`potencia 98,6 hp`). Value and unit both differ, so
the AND set empties against a text written the other
way. No queued slice (nights 1-38) covers power: the
unit-conversion slice covers exact-integer length/
mass/volume/time only (no power, no decimals), night30
broadband speed, night24 battery, night17 temperature.
Dedupe grep 2026-12-18 over all night manifests and
queued `aurix/*.py` for `potencia|cavalo|torque|kw|hp`
found no power slice (only unrelated `kw` kwargs in
cloned code); footwear (`sapato`) is refused by
night29 clothing size, so shoe size was left aside as
brand/gender-variable, and hectare/alqueire as
regionally ambiguous.

Declared closed table (never extended or snapped):
34 cv ladder values 60, 70, 75, 80, 85, 90, 95, 100,
105, 110, 115, 120, 125, 130, 135, 140, 145, 150, 160,
170, 180, 190, 200, 220, 240, 250, 260, 280, 300, 320,
350, 400, 450, 500. Each maps by the exact factors
1 cv = 0.73549875 kW and 1 cv = 75/76.040224 hp,
rounded half-up to one decimal (the precision BR
spec sheets print): e.g. 100 cv = 73,5 kW = 98,6 hp;
140 cv = 103,0 kW = 138,1 hp; 200 cv = 147,1 kW =
197,3 hp. Rounded kW and hp values are unique across
the ladder (checked at design time), so reverse
lookup is exact. Off-ladder values (`101 cv`,
`73,6 kw`, `99 hp`) are refused, never snapped to a
neighbour. Decimal comma and dot both parse; the
index tokenizer splits `73,5` into `73 5`, so rewrites
use that token shape (`73 5 kw`, attached `73 5kw`,
integer `100 cv`/`100cv`); a `.0` value also rewrites
in integer form (`103 kw`).

Guards (context mandatory, anti-ambiguity):
- A power context token is mandatory in the query:
  `potencia`, `motor`, `carro`, `moto`, `veiculo`,
  `automovel`. Bare `100 cv` untouched (`cv` is also
  curriculo; `hp` is also a brand).
- Refused outright when present outside the matched
  span: other-sense/energy words (`curriculo`,
  `emprego`, `vaga`, `impressora`, `notebook`,
  `consumo`, `energia`, `kwh`, `conta`, `luz`,
  `torque`).
- Exactly one power value per query; any leftover
  digit term outside the matched span refuses the
  query; hundredths (`73,55 kw`), leading zeros
  (`0100 cv`), zero, spelled numbers and off-table
  units (`watts`, `kwh`) refused.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated
  `power_unit_equivalence` + `transformed_query`,
  only when AND is empty. Default byte-identical.

Honest limitations: ladder covers common car/moto
powers only; real spec sheets sometimes round kW/hp
to integers or two decimals, which this slice refuses
rather than snaps (except declared `.0` integer
form), so recall on real corpora is bounded; `moto`/
`carro` context can still false-rescue in odd corpora,
bounded by mandatory context + empty-AND + slot cap +
annotation. Synthetic fixture only (mechanism, not
real-corpus quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on
publication): cv_query (cv + context against kW
texts, n=12), kw_query (kW decimal + context against
cv texts, n=12), hp_query (hp decimal + context
against cv texts, n=12), correct, nonsense, guard.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
