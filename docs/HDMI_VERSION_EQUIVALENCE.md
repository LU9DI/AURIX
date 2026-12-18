# HDMI version equivalence (opt-in/shadow)

Gap: PT-BR catalog texts name the same HDMI class
by version or by bandwidth with different tokens:
`cabo hdmi 2.1`, `cabo hdmi 48 gbps` are one class;
likewise `monitor hdmi 2.0` / `hdmi 18 gbps` and
`tv hdmi 1.4` / `hdmi 10,2 gbps`. AND empties
across notations.

Closed declared table (version class, no snap):
`hdmi 1.4`/`hdmi1.4` <-> `hdmi 10,2 gbps`/
`hdmi 10.2gbps`; `hdmi 2.0`/`hdmi2.0` <->
`hdmi 18 gbps`/`hdmi 18gbps`; `hdmi 2.1`/
`hdmi2.1` <-> `hdmi 48 gbps`/`hdmi 48gbps`
(dot/comma forms tokenize split: `2.1` -> `2 1`,
`10,2` -> `10 2`).
Context token mandatory outside the matched span:
cabo/monitor/tv/televisor/placa/projetor/adaptador/
entrada/porta; bare `hdmi 2.1` refused
(shadow-conservative).
Off-table `hdmi 1.3`, `hdmi 2.2`, `hdmi 2.1a`,
`hdmi 8 gbps`, `hdmi 40 gbps`, spelled-out numbers,
two classes in one query, a trailing single-letter
revision suffix (`hdmi 2.1 a`), and leftover digit
terms (e.g. `4k`/`8k` resolution sense) refused,
never snapped.
Guard senses refused: usb/displayport/thunderbolt/
ethernet/wifi/bluetooth (other links), arc/earc
(audio-return sense, not bandwidth), tipo/type/
conector (connector-shape sense), carregador/
carregamento/watts (power sense), internet/plano/
download/upload (broadband sense, night30).
Nothing wired into ContentIndex.search; working
AND query untouched; rescue additive capped
floor(limit*3/10), annotated
`hdmi_version_equivalence` + `transformed_query`,
only when AND is empty. Default byte-identical
(candidates="relaxed", ranking "current", BM25
opt-in).

## Pre-registered synthetic gate (frozen before run)

Synthetic fixture only (mechanism, not real corpus).
Arms version_query/compact_query/speed_query, n=9
each (3 rows x 3 contexts cabo / monitor / tv):
Recall@10 delta >= +0.50, sign p < 0.01,
only-baseline = 0. Controls correct/nonsense/guard
identical to baseline. Rescue p95 < 80 ms. No
holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion to default = Lucas gate
(real consenting corpus + decision).
