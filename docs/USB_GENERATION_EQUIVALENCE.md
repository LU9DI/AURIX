# USB generation equivalence (opt-in/shadow)

Gap: PT-BR catalog texts name the same USB speed
class with different tokens after the USB-IF
renaming: `cabo usb 3.0`, `cabo usb 3.2 gen 1`,
`cabo usb 5 gbps` are one class; likewise
`pendrive usb 3.1 gen 2` / `usb 3.2 gen 2` /
`usb 10 gbps`. AND empties across notations.

Closed declared table (speed class, no snap):
480 Mbps <-> `usb 2.0`/`usb2.0`;
5 Gbps <-> `usb 3.0`/`usb3.0`/`usb 3.2 gen 1`;
10 Gbps <-> `usb 3.1 gen 2`/`usb 3.2 gen 2`;
20 Gbps <-> `usb 3.2 gen 2x2`.
Speed forms: `usb 480 mbps`, `usb 480mbps`,
`usb 5 gbps`, `usb 5gbps`, `usb 10 gbps`,
`usb 10gbps`, `usb 20 gbps`, `usb 20gbps`
(dot forms tokenize split: `3.0` -> `3 0`).
Context token mandatory outside the matched span:
cabo/pendrive/hub/porta/notebook/adaptador; bare
`usb 3.0` refused (shadow-conservative).
Ambiguous bare `usb 3.1` and `usb 3.2` (no gen),
off-table `usb 1.1`, `usb 4`/`usb4`, `usb 40 gbps`,
spelled-out numbers, two classes in one query, and
leftover digit terms refused, never snapped.
Guard senses refused: thunderbolt/hdmi/ethernet/
wifi/bluetooth (other links), tipo/type/conector
(connector-shape sense, not speed), carregador/
carregamento/watts (power sense), internet/plano/
download/upload (broadband sense, night30).
Nothing wired into ContentIndex.search; working
AND query untouched; rescue additive capped
floor(limit*3/10), annotated
`usb_generation_equivalence` + `transformed_query`,
only when AND is empty. Default byte-identical
(candidates="relaxed", ranking "current", BM25
opt-in).

## Pre-registered synthetic gate (frozen before run)

Synthetic fixture only (mechanism, not real corpus).
Arms legacy_query/gen_query/speed_query, n=12 each
(4 rows x 3 contexts cabo / pendrive / hub):
Recall@10 delta >= +0.50, sign p < 0.01,
only-baseline = 0. Controls correct/nonsense/guard
identical to baseline. Rescue p95 < 80 ms. No
holdout spent (NFCorpus/FiQA/ArguAna/SQuAD
untouched); promotion to default = Lucas gate
(real consenting corpus + decision).
