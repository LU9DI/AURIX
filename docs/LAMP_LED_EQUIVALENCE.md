# Lamp LED equivalence (opt-in/shadow, night65)

Status: local slice only, NOT published. Base handed off:
LU9DI/AURIX main `8dc1ad9` (#187). Zero tracked files
modified; nothing wired into the default search path;
default stays byte-identical. Promotion/default and any
real consenting corpus are Lucas's gates. Spent holdouts
are never reused; this gate is synthetic only.

## Equivalence (PT-BR)

Brazilian lamp listings name the same nominal light
output two ways: by the LED wattage actually consumed
and by the incandescent wattage it replaces
("equivalente a"). This slice maps one spelling to the
other, in both directions, and nothing else:

- `lampada led 9w` / `lampada led de 9 watts`
  -> `lampada incandescente 60w`
- `lampada incandescente 60w` -> `lampada led 9w`

Technology token and wattage are swapped together;
swapping wattage alone would change the meaning.

## Closed declared table (no arithmetic, no snap)

Only these 6 nominal pairs exist for this slice
(LED W <-> incandescente W):
5=40, 7=50, 9=60, 12=75, 15=100, 20=150.
The two sides share no value. This is a declared
trade convention, not physics: real equivalence is by
lumens and varies by brand/model, which is why this
stays opt-in/shadow. Any other wattage (LED 8w/10w,
incandescente 45w/200w), a decimal (4,5w), or a
technology/wattage mismatch (`lampada led 60w`,
`lampada incandescente 9w`) is refused, never snapped
or scaled by arithmetic.

## Mandatory context and refusals

A context token outside the technology/wattage span is
mandatory (closed list): lampada, lampadas. Exactly one
technology token (led, incandescente, incandescentes)
and exactly one wattage (`9w`, `9 w`, `9 watt`,
`9 watts`) are required, in either order. Bare
`led 9w` without `lampada` is refused.

Refused (transform returns None, baseline untouched):
off-table/decimal/spelled-out wattages; two wattages or
two technology tokens; leftover digits (quantity
`2 lampadas led 9w`, voltage `lampada led 9w 220v`,
socket `lampada led 9w e27`, lumens `800lm` — none of
these are modelled); guard senses: motor/carro/moto
(engine power, another slice), chuveiro/aquecedor/
forno/microondas/geladeira (appliance wattage),
fluorescente/halogena/neon/vapor/sodio/mercurio
(other lamp technologies), tv/monitor/celular/fonte/
carregador, aquario/grow/uv/infravermelho (specialty
lamps whose wattage is not interchangeable this way).
Accents and case are folded.

## Rescue contract

Wrapper only. The AND search runs first, untouched.
Only when it returns empty does the wrapper retry with
the transformed query, capped at floor(limit*3/10)
results, each annotated `lamp_led_equivalence` and
`transformed_query`. Non-empty AND results are
returned exactly as received.

## Pre-registered synthetic gate (written before measuring)

Fixture: two synthetic corpora, one holding only
incandescent-form documents, one only LED-form
documents, one document per table pair plus
distractors; queries in the opposite spelling
(3 phrasings per pair per direction, n=18 per
direction). A tiny standalone AND index stands in for
the real index (no clone; pytest absent in this VM,
declared, nothing installed; tests run via a manual
harness). This measures mechanism, not a real corpus.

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

6 declared nominal pairs only; other common wattages
(LED 4,5w/6w/10w/13w/18w, incandescente 25w/200w)
under-fire by design. Nominal equivalence ignores
lumens, colour temperature, socket (E27/GU10),
voltage (127v/220v/bivolt) and brand variance — any
such digit in the query refuses rather than guesses.
A listing saying only "equivalente a 60w" without
naming a technology is not covered. Synthetic fixture
proves mechanism, not retrieval quality on real data.
