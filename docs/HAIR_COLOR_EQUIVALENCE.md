# Hair-color shade equivalence (opt-in/shadow, PT-BR)

Gap: Brazilian shoppers search hair dye by universal
shade code (`tintura 7.0`) while catalogs label the
same shade by name (`tintura loiro medio`), and vice
versa, with disjoint tokens, so AND empties across
notations.

Closed declared table (9 rows, no arithmetic, no snap;
index-token forms, dot/comma split; `louro` spelling
variant of `loiro` included):
- `1.0` <-> `preto`
- `3.0` <-> `castanho escuro`
- `4.0` <-> `castanho medio`
- `5.0` <-> `castanho claro`
- `6.0` <-> `loiro/louro escuro`
- `7.0` <-> `loiro/louro medio`
- `8.0` <-> `loiro/louro claro`
- `9.0` <-> `loiro/louro muito claro`
- `10.0` <-> `loiro/louro clarissimo`
Ambiguous `2.0` (brand-dependent: preto vs castanho
escuro) deliberately excluded; bare `loiro`/`castanho`
(no height) and bare `70`-style codes refused.

Rules: hair context mandatory outside the span (closed
list: tintura, coloracao, tonalizante, cabelo, cabelos,
capilar, mechas, luzes, salao, cabeleireiro, colorista,
nuance, colorir, tingir, permanente, descoloracao,
matizador, banho, brilho). Bare, off-table (2.0, 11.0,
12.0, reflex codes 7.1/7.3/6.66), spelled-out, two-form,
and leftover-digit queries are refused, never snapped.
Guard senses refused: barba/bigode/sobrancelha/cilios
(other hair, different product lines), henna/
descolorante/oxigenada (different chemistry), peruca/
aplique/extensao (synthetic hair), maquiagem/batom/
esmalte/base/corretivo (makeup shades), parede/
acrilica/latex/automotiva/carro/moto/tecido/couro/
sapato/bolsa (paint/goods senses of preto/castanho),
and reflex words acinzentado/a, dourado/a, cobre,
acobreado/a, vermelho/a, mogno, chocolate, mel,
caramelo, azulado/a, violeta, perolado/a, irisado/a,
mate (a reflex changes the shade; x.0 is the neutral
row only). Wrapper only: nothing wired into
ContentIndex.search, AND untouched, default
byte-identical; rescue additive, capped
floor(limit*3/10) over a relaxed baseline, annotated
`hair_color_equivalence` + `transformed_query`, only
when AND is empty.

## Pre-registered synthetic gate (frozen before measuring)

Fixture: tiny standalone AND/relaxed index standing in
for ContentIndex (no clone in staging; pytest absent in
VM, declared, nothing installed; tests via manual
harness). Arms: code_query (9 code forms -> name docs),
name_query (9 name forms -> code docs), each row x 4
contexts (tintura, coloracao, tonalizante, cabelo);
correct (same-notation docs), nonsense, guard controls.

Pass criteria, frozen before first execution:
- each rescue arm Recall@10 delta >= +0.50, sign-test
  p < 0.01, only-baseline == 0;
- correct/nonsense/guard result id lists identical to
  baseline (all cases);
- rescue p95 < 80 ms.
Holdouts NFCorpus/FiQA/ArguAna/SQuAD untouched, never
reused for tuning. Synthetic fixture proves mechanism
only; promotion/default requires a real consenting
corpus and Lucas's decision (gate). Base: LU9DI/AURIX
main 8dc1ad9 (#187) as handed off; live main not
re-checked; re-dedupe against live main is mandatory
before any publication.
