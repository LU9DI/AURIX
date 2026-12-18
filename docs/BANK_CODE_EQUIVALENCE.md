# Bank code/name equivalence (opt-in/shadow) — pre-registration

Gap: PT-BR banking texts name the same institution by
its 3-digit Febraban compensation code (`banco 341`,
`codigo 237`, `transferencia 260`) or by name
(`banco itau`, `banco bradesco`, `nubank
transferencia`). Code and name share no token, so the
AND set empties against a text written the other way.
No queued slice covers it: dedupe grep 2026-12-18 over
all `aurix-night*/MANIFEST*.md` (nights 3,5,6,8-46
present) for `febraban|bank.code|banco 341|nubank|
bradesco` found no match. Closest neighbours are
distinct: foreign-currency ISO codes and language ISO
codes (other code systems), identifiers (CPF/CNPJ/
phone/CEP/plate), state UF (geography). Live GitHub
main was NOT re-checked this run; re-dedupe against
live main is mandatory before publication.

Declared closed table (subset of major institutions,
never extended or snapped): 12 rows, exact 3-digit
code = name forms:
001=banco do brasil, 033=santander/santander brasil,
077=inter/banco inter, 104=caixa economica/caixa
economica federal, 136=unicred, 237=bradesco,
260=nubank/nu pagamentos, 341=itau/itau unibanco,
422=safra, 655=bv/votorantim, 748=sicredi,
756=sicoob. Other real codes are deliberately NOT
declared and are refused, never snapped to a
neighbour row. Codes are exact strings: leading zeros
are part of the code (`001`, `033` accepted; `01`,
`1`, `33`, `0341` refused). Bare `caixa` (box/
cashier), bare `nu`, decimals (`341,0`) and spelled
numbers refused.

Guards (context mandatory, anti-ambiguity):
- A banking context token is mandatory OUTSIDE the
  matched span: `banco`, `codigo`, `febraban`,
  `transferencia`, `ted`. Bare `341`, bare `itau`,
  bare `inter`/`safra` (other senses) and even the
  full official name alone (`banco do brasil`,
  `caixa economica federal`) are untouched.
- Refused outright when present outside the matched
  span: account senses (`agencia`, `conta`, `digito`,
  `cartao`, `fatura`, `boleto`), credit senses
  (`emprestimo`, `financiamento`), stock senses
  (`acao`, `acoes`, `bolsa`, `dividendo`), amount
  senses (`preco`, `reais`, `valor`), other code
  systems (`cpf`, `cnpj`, `cep`, `barras`,
  `rastreio`, `ddd`, `operadora`, `produto`, `erro`,
  `area`), `central` (Banco Central sense) and
  harvest senses of `safra` (`soja`, `milho`,
  `colheita`, `agricola`).
- Exactly one institution expression per query (two
  codes, two names, or code+name refuse); any
  leftover digit term outside the matched span
  refuses the query.
- Nothing wired into `ContentIndex.search`; working
  AND query untouched; rescue additive, capped
  floor(limit*3/10), annotated `bank_code_equivalence`
  + `transformed_query`, only when AND is empty.
  Default byte-identical.

Honest limitations: declared subset only (12 of
hundreds of Febraban codes; undeclared institutions
refused by design, coverage partial); code/name
identity only — a text carrying a context token plus
the code as an amount/account fragment can still be
rescued against a name query, hence opt-in/shadow.
Synthetic fixture only (mechanism, not real-corpus
quality).

## Frozen synthetic gate (before first execution)

Arms over a tiny standalone AND/relaxed index (staging
has no repo clone; same search/vocabulary_report
surface; re-check live ContentIndex API on publication):
code_query (code + context against name texts, n=12),
name_query (name + context against code texts, n=12),
febraban_query (`febraban` + code against `febraban` +
name texts, n=12), alias_query (declared secondary
name form + context against code texts, 6 rows x 2,
n=12), correct, nonsense, guard. Repeaters share only
the context token (boosted) so partial match cannot
identify targets.
PASS iff: each rescue arm Recall@10 delta >= +0.50,
sign p < 0.01, only-baseline == 0;
correct/nonsense/guard identical to baseline; rescue
p95 < 80 ms. Synthetic only (mechanism, not
real-corpus quality); no holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion =
Lucas gate (real consenting corpus + his decision).
