# Semantic shadow (PR-ready, NOT pushed — aguardando ratificação Lucas/GPT)
Flag `AURIX_SEMANTIC_SHADOW=1`, default OFF. Lazy load só no 1º uso com flag on.
Fail-closed: erro de loader/candidato retorna baseline BM25F inalterado, sem retry de loader.
Shadow nunca altera ranking/promoção; telemetria agregada sem texto de query/doc.
Motivo: paráfrase 12/30, bi-encoder/static não promoveram (NOITE.md); shadow mede sem risco.
Gate de promoção: bateria paráfrase dificuldade controlada, n maior, hipótese congelada, RAM isolada <0,4GiB, known-item sem regressão.

## Input guard (fail-closed)
Before normalization/tokenization/encoder load: raw length >4000 chars →
`too_long` (no silent truncation); no alphanumeric token → `empty`; all
tokens PT/EN stopwords → `stopwords_only`; all useful tokens noise
(digits-only, long hex/hash, vowel-less random strings) → `vocab_invalid`
(minimal: valid PT OOV/conceptual queries are NOT blocked — that mismatch
is exactly what the encoder rescues; 0/480 battery queries blocked).
Guarded queries never load or
run the candidate, baseline is returned unchanged, and telemetry counts
`skipped_guard` by reason (excluded from shadow N, no query text).
