# DOI equivalence (resolver/anchor/percent-encoding) — opt-in/shadow

Status: local slice, NOT published, NOT promoted. Default
search byte-identical; nothing wired into
`ContentIndex.search`. Promotion requires a real consenting
corpus and Lucas's decision (his gate). Synthetic evidence
only; spent holdouts (NFCorpus/FiQA/ArguAna/SQuAD)
untouched. Format equivalence only: a well-formed DOI
string proves nothing about whether the work exists.
Synthetic DOIs in fixtures only; no resolver lookup, no
network.

## Gap

The same DOI circulates as bare `10.1590/synth-1abc`,
anchored `doi:10.1590/synth-1abc`, resolver URL
`https://doi.org/10.1590/synth-1abc` (legacy
`http://dx.doi.org/...`), and percent-encoded inside a URL
(`.../synth%2D1abc`, `.../synth%2F1abc`). Tokenisation
splits on punctuation, so resolver/anchor tokens
(`https`/`doi`/`org`/`dx`) empty the AND set against a
bare-form document, and percent-encoding breaks the suffix
token itself (`synth%2D1abc` -> `synth`, `2d1abc`, sharing
no token with the document's `1abc`). Honest scope: when
the suffix token is unique and unencoded, the relaxed
fallback usually finds the target by partial match anyway;
the measured failure is the encoded/resolver form in a
corpus where prefix (`10.1590`) and context terms are
shared by many documents, so partial match does not
identify the target. No queued slice reads a DOI: ISBN
(night15) explicitly refuses `doi` context, identifier is
letters-only code concatenation, numeric refuses long
digit terms. Verified 2026-12-18 by grep over the clean
`8dc1ad9` repo (only `dois` hits) and
`aurix-night*/MANIFEST*.md` (DOI only as an ISBN guard
word). CPF/CNPJ remains passed over (personal identifiers).

## Mechanism

`aurix/doi_equivalence.py`, opt-in wrapper
`search_doi_equivalence`. A unit is parsed with optional
consumed resolver/anchor (`http(s)://doi.org/`,
`http(s)://dx.doi.org/`, `doi.org/`, `dx.doi.org/`,
`doi:`/`doi `), prefix `10.` + 4-9 digit registrant code,
and a suffix of 2-80 chars starting alphanumeric, charset
alphanumerics plus `-._;()/:` and percent-encoding.
Percent-escapes are decoded only when the decoded char is
alphanumeric or one of `-._~()/`; the canonical form is
the lowercased decoded DOI. Equivalent index-token forms:
bare, `doi` + bare, `doi org` + bare, `https`/`http`
`doi org` + bare, `dx doi org` + bare and its
`https`/`http` variants, shortest first; if the suffix
contains `/`, also the `%2F`-encoded token form (bare and
`doi`-anchored). Rescue is additive only when the working
AND query is empty, capped at floor(limit*3/10) fresh hits
interleaved after baseline, each annotated
`doi_equivalence=True` + `transformed_query`. At most 2
units and 16 rewrites. Stated limitation: index tokens do
not distinguish suffix punctuation (`synth-1abc` vs
`synth_1abc` share a token form), so this is token-level
equivalence, opt-in/shadow only, never default.

## Guards (refuse whole query, baseline untouched)

- Prefix other than `10.` + 4-9 digits, missing/short/
  over-long suffix, suffix starting with punctuation, or
  `..` in the suffix refuses.
- Invalid percent-escape (`%zz`, truncated `%2`) or an
  escape decoding outside the allowed set refuses; a DOI
  is never "repaired" into a different DOI.
- Placeholder suffixes (`example`, `test`, all-same-char,
  `123456`) refuse. Trailing sentence punctuation
  (`.`, `,`, `;`, `:`) is stripped from the suffix.
- Context words `isbn`/`issn`/`cpf`/`cnpj`/`cep`/
  `telefone`/`celular`/`whatsapp`/`placa`/`protocolo`/
  `pedido` refuse (other-identifier territory).
- A `doi` anchor or `doi.org` host without a valid unit,
  a non-DOI URL (`://` leftover, e.g. another host
  carrying a DOI-shaped path), or a malformed
  `10.<digits>/` leftover refuses.

## Pre-registered synthetic gate (frozen before first run)

Fixture: `aurix/evaluation/doi_equivalence.py`, new
deterministic synthetic data. Shared prefix `10.1590` and
context `artigo`, with repeater documents matching the
shared terms, so partial match cannot identify targets.
Arms, 20 cases each: `encoded_url_query` (query
`https://doi.org/10.1590/synth%2D<i>abc artigo`, doc bare
decoded), `encoded_anchor_query` (query
`doi:10.1590/synth%2D<i>xyz artigo`, doc bare decoded),
`encoded_bare_query` (query bare percent-encoded, doc
resolver-URL decoded); controls `correct` / `nonsense` /
`guard`.

PASS iff all of:
- each arm target Recall@10 delta >= +0.50 vs relaxed
  baseline, one-sided paired sign test p < 0.01,
  zero baseline-only cases;
- correct/nonsense/guard results identical to baseline
  (modulo annotation fields), all controls;
- rescue p95 < 80 ms/query.

Runner:
`PYTHONPATH=. python3 research/retrieval-quality/run_doi_equivalence.py`
