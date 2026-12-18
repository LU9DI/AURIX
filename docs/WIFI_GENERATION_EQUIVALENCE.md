# Wi-Fi generation equivalence (opt-in/shadow)

Gap: PT-BR network texts name the same Wi-Fi
generation with different tokens: `roteador wifi 6`,
`roteador wi-fi 6`, `roteador 802.11ax`,
`roteador ieee 802.11ax`. AND empties across the
marketing name and the IEEE standard name.

Closed declared table (generation <-> IEEE suffix,
no snap): 4<->802.11n, 5<->802.11ac, 6<->802.11ax,
7<->802.11be. Forms per row: `wifi N`, `wi fi N`
(hyphenated `wi-fi N` tokenizes the same),
`802 11xx` (`802.11xx`), `ieee 802 11xx`.
Context token mandatory outside the matched span:
roteador/rede/internet/modem; bare `wifi 6` or
`802.11ax` refused (shadow-conservative).
Off-table generations/standards (wifi 3, wifi 8,
802.11g/ad/ay/ah), Wi-Fi 6E (`6e`, `6ghz` leftover
digit terms), bare `ax`, spelled-out numbers, two
generations in one query, and leftover digit terms
refused, never snapped. Guard senses refused:
bluetooth/ethernet/cabo/celular/chip/movel (other
links), ghz/mhz/mbps/gbps/velocidade/download/
upload/plano (band/speed sense, night30 broadband
territory). Nothing wired into ContentIndex.search;
working AND query untouched; rescue additive capped
floor(limit*3/10), annotated
`wifi_generation_equivalence` + `transformed_query`,
only when AND is empty. Default byte-identical
(candidates="relaxed", ranking "current", BM25
opt-in).

## Pre-registered synthetic gate (frozen before run)

Synthetic fixture only (mechanism, not real corpus).
Arms wifi_query/wifispaced_query/std_query/
ieee_query, n=12 each (4 rows x 3 contexts
roteador / rede / internet): Recall@10 delta
>= +0.50, sign p < 0.01, only-baseline = 0.
Controls correct/nonsense/guard identical to
baseline. Rescue p95 < 80 ms. No holdout spent
(NFCorpus/FiQA/ArguAna/SQuAD untouched); promotion
to default = Lucas gate (real consenting corpus +
decision).
