# Aurix — camada de curtos 50–199 + pipeline além-BM25 sobre 9,04M (2026-12-25/26)

**Veredito honesto, em duas partes (critérios do `PREREG.md`, gravado antes de medir):**

- **Camada de curtos fundida por RRF peso igual: FAIL.** Cobertura de relevantes
  foi recuperada (6.400/8.566 = 74,7% → **8.187/8.566 = 95,6%**, +20,9 pp), mas a
  precisão caiu: Recall@10 fundido **445/700 (63,6%)** contra baseline 451/700
  (64,4%) e meta pré-registrada ≥465; Recall@30 510/700 contra 513 e meta ≥520;
  arguana caiu 76→57 e dbpedia 134→126 (limite era cair no máximo 2 pp por
  conjunto). Só hotpotqa ganhou forte: 241→262 (80,3%→87,3%).
- **Rerank local char/palavra sobre o fundido: PASS.** Recall@10 **472/700
  (67,4%)**, +27 sobre o fundido (meta era +7) e **+21 sobre o baseline BM25
  9M**, sem conjunto caindo vs fundido. Por conjunto vs baseline: hotpotqa
  265/300 (88,3%, +24), dbpedia 130/200 (65,0%, −4), arguana 77/200 (38,5%, +1).
  Recall@30 rerank 516/700 (73,7%) vs baseline 513.

Ou seja: a hipótese "curtos recuperam cobertura sem derrubar precisão" é
**falsa para fusão RRF de peso igual** e **verdadeira no pipeline completo com
rerank** — mas o PASS pré-registrado dos curtos era sobre o fundido, então fica
FAIL registrado, sem redefinir critério depois do resultado. Gate formal do
Aurix segue FAIL, held-out 600 trancado, meta 144/180 não atingida; esta rodada
é BM25 inglês sobre corpus público, não gate nem capacidade em português.

Trabalho local CPU, custo zero, sem download novo, sem deletar/mover nada, sem
deploy, corpus principal somente leitura (`mode=ro`), nenhum código baixado
executado. Quarentena fora: FEVER/NQ (CC BY-NC-SA), Gutenberg, Stack Exchange,
MS MARCO e demais de `EXCLUDED.md`. MiniLM não estava em cache local e
sklearn/sentence-transformers não estão instalados; o sinal pré-registrado
TF-IDF char/palavra em Python puro foi o usado, sem download pesado.

## Ingestão dos curtos (50 ≤ len(texto limpo) < 200)

Mesmas 15 fontes licenciadas e mesma ordem de prioridade da ingestão principal,
mesmo parsing/limpeza/filtro de segredo (padrão importado do `run.py` original),
e-mail redigido, share-alike e licença marcados por registro, split 80/10/10.

Totais: **4.798.438 candidatos** de 14.874.605 vistos; **3.931.062 mantidos**
após dedup global SHA-256 (texto normalizado) contra os 9,04M (dup 3.090) e
entre curtos (dup 864.286). Corpus combinado único: **12.968.217 docs**
(9.037.155 + 3.931.062). Fora da faixa: longo ≥200 = 9.842.622 (já na camada
principal ou filtrado lá), curto demais <50 = 224.836, segredo na faixa = 8.709.
Fechamento aritmético exato por fonte e global:
candidatos + curto_demais + segredo = 5.031.983 (os curtos <200 originais);
vistos = 14.874.605.

| fonte | vistos | candidatos | mantidos | dup 9M | dup curtos | <50 | segredo |
|---|---:|---:|---:|---:|---:|---:|---:|
| wikimedia-simplewiki | 287.013 | 24.441 | 24.441 | 0 | 0 | 148 | 12 |
| wikimedia-enwikibooks | 91.018 | 7.074 | 7.073 | 0 | 1 | 4.343 | 15 |
| wikimedia-enwikiquote | 75.608 | 196 | 196 | 0 | 0 | 2.159 | 0 |
| wikimedia-enwikiversity | 54.526 | 6.582 | 6.547 | 0 | 35 | 2.756 | 8 |
| wikimedia-enwikivoyage | 35.003 | 1.157 | 1.156 | 0 | 1 | 26 | 0 |
| wikimedia-enwikinews | 22.366 | 128 | 128 | 0 | 0 | 15 | 0 |
| beir-hotpotqa | 5.233.329 | 2.333.877 | 2.333.562 | 84 | 231 | 51.473 | 4.916 |
| beir-dbpedia-entity | 4.635.922 | 1.420.449 | 585.667 | 2.790 | 831.992 | 36.829 | 3.033 |
| beir-arguana | 8.674 | 42 | 41 | 0 | 1 | 1 | 0 |
| openalex | 4.389.132 | 1.004.107 | 971.867 | 216 | 32.024 | 127.067 | 723 |
| squad | 20.239 | 306 | 305 | 0 | 1 | 0 | 0 |
| docs-mdn | 14.829 | 3 | 3 | 0 | 0 | 0 | 0 |
| docs-kubernetes | 2.610 | 57 | 57 | 0 | 0 | 19 | 1 |
| docs-rust-book | 477 | 2 | 2 | 0 | 0 | 0 | 0 |
| docs-github | 3.859 | 17 | 17 | 0 | 0 | 0 | 1 |
| **total** | **14.874.605** | **4.798.438** | **3.931.062** | **3.090** | **864.286** | **224.836** | **8.709** |

Alias BEIR de curtos: 832.224 para kept na camada de curtos, 2.874 para kept
nos 9M. Fechamento candidatos = mantidos + dup9M + dup_curtos verificado por
script em todas as fontes.

Leitura: dup entre curtos é dominado por DBpedia contra HotpotQA (mesma
Wikipedia), como nos longos. Dup contra 9M é pequeno (3.090) porque texto
idêntico tem o mesmo comprimento — só colide quando título compensa.

## Medição pareada (mesmo lote fresco selado 700, sem reselecionar)

Selo verificado antes de pontuar: SHA-256
`11746db9d23b86672fbb3d12dae5675c3e716e28b8f9c19ef878a7104ef814eb`.
Consulta idêntica ao baseline (stopwords fora, máx. 16 termos, OR, arguana sem
same-id), top-100 por camada, fusão RRF k=60 declarada no PREREG.
**BM25 só 9M reproduziu o baseline exatamente**: 451/700 @10, 513/700 @30,
cobertura 6.400/8.566 — a comparação pareada é válida.

| conjunto | n | cobertura antes→depois | 9M @10/@30 | curtos @10/@30 | fundido @10/@30 | rerank @10/@30 |
|---|---:|---|---:|---:|---:|---:|
| hotpotqa | 300 | 492/600 (82,0%) → 588/600 (98,0%) | 241/254 | 65/70 | **262/277** | **265/279** |
| dbpedia-entity | 200 | 5.715/7.766 (73,6%) → 7.402/7.766 (95,3%) | 134/159 | 55/71 | 126/150 | 130/148 |
| arguana | 200 | 193/200 (96,5%) → 197/200 (98,5%) | 76/100 | 1/2 | 57/83 | 77/89 |
| **pooled** | **700** | **6.400/8.566 (74,7%) → 8.187/8.566 (95,6%)** | **451/513** | **121/143** | **445/510** | **472/516** |

MRR@10: 9M hotpotqa 0,587 / dbpedia 0,376 / arguana 0,198 (iguais ao baseline);
fundido 0,485 / 0,359 / 0,164; rerank 0,672 / 0,339 / 0,232.

Transições pareadas @10 (ganho/perda de queries):
fundido vs 9M — hotpotqa +32/−11, dbpedia +5/−13, arguana +0/−19.
rerank vs 9M — hotpotqa +33/−9, dbpedia +6/−10, arguana +1/−0.
rerank vs fundido — hotpotqa +5/−2, dbpedia +5/−1, arguana +20/−0.

Mecanismo do negativo (mesmo destaque do positivo): em arguana os relevantes
são argumentos longos (curtos sozinhos acertam 1/200), mas o RRF injeta curtos
distratores nos primeiros ranks e derruba 19 queries; em dbpedia, mesmo com
+1.687 relevantes cobertos, distratores curtos custam 13 queries contra 5
ganhas. Em hotpotqa, onde o relevante curto era o teto, o ganho domina.
O rerank char/palavra corrige a maior parte da diluição porque pontua o texto
de verdade, não só o rank da camada.

Relevantes ainda ausentes depois dos curtos: 376 doc_ids (dbpedia 361,
hotpotqa 12, arguana 3) — dbpedia 327 com <50 chars e 34 por filtro de
segredo; hotpotqa 12 por segredo; arguana 1 segredo e 2 não encontrados no
corpus BEIR. Baixar o piso para <50 recuperaria no máximo 327 relevantes
dbpedia, ao custo de docs quase vazios; filtro de segredo conservador
(palavra "secret/password" em texto comum) custa 47 relevantes neste lote.

## Latência (medida com 4 workers em CPU compartilhada de 1,5 núcleo; comparável entre camadas, não é latência de produção)

- BM25 9M top-100: mediana 8,52 s/query, p95 19,60 s, média 9,69 s
  (hotpotqa mediana 8,46 s; dbpedia 2,08 s; arguana 13,82 s).
- BM25 curtos top-100 (3,93M docs curtos): mediana 0,67 s, p95 2,34 s,
  média 0,93 s — cerca de 10× mais rápido que a camada principal.
- Medição completa das 700 queries nas duas camadas: 1.877,8 s de parede.
- Rerank: triagem 70 queries em 11,2 s (extrapolado 111,6 s ≤ limite de
  30 min do PREREG); completo 700 em 86,0 s, CPU local, sem download.

## Critérios pré-registrados, um a um

Camada de curtos (fundido): cobertura +≥5 pp **SIM** (+20,9 pp);
Recall@10 ≥465 **NÃO** (445); Recall@30 ≥520 **NÃO** (510);
nenhum conjunto cai >2 pp **NÃO** (arguana −9,5 pp, dbpedia −4,0 pp).
⇒ **FAIL**.

Rerank: Recall@10 ≥ fundido+7 **SIM** (472 ≥ 452);
nenhum conjunto cai >2 pp vs fundido **SIM** (todos sobem).
⇒ **PASS**.

## Incidentes e emendas declaradas

- Restart do serviço durante a extração matou os workers com hotpotqa,
  openalex, enwikibooks e enwikiquote em andamento; fontes concluídas estavam
  em cache (simplewiki, dbpedia) e a extração retomou sem duplicar — os
  fechamentos por fonte conferem com a ingestão principal.
- Nenhuma emenda de fórmula, fusão, limiar ou lote. Compressão gzip nível 1
  nos candidatos intermediários (só velocidade, sem efeito em conteúdo).
- Dedup entre curtos via SQL levou 1.408 s (join contra 9M: 140 s); registrado
  porque é o gargalo de ingestão, não de consulta.

## enwiki parcial (não tocado)

`enwiki-latest-pages-articles.xml.bz2`: 19.135.261.869 bytes em disco,
log do curl encerra com transferência fechada faltando 6.873.623.660 bytes
(total esperado 26.008.885.529, ~73,6%), parado desde 2026-12-25 19:27 UTC.
Não foi aberto, retomado nem ingerido. enwiktionary (1.701.384.687 bytes) e
enwikisource (3.453.940.263 bytes) mostram 100% nos logs de curl, mas não
foram verificados (hash/bzip2) nem tocados nesta rodada — fora do PREREG.

## Artefatos

- `PREREG.md` — hipótese, fusão, fórmula do rerank e PASS/FAIL antes de medir.
- `ingest.py` (extração + dedup + índice, retomável), `measure.py`,
  `rerank.py`, `analysis_missing.py` — reproduzíveis, somente leitura no corpus
  principal e nas fontes raw.
- `shorts-<fonte>.jsonl.gz` (15 shards, licença/share-alike por registro),
  `shorts.sqlite` (FTS5 curtos + tabelas cand/alias/meta), `candidates/`
  (candidatos pré-dedup + stats por fonte).
- `per-query.jsonl` (top-100 das duas camadas + fundido + cobertura por query),
  `per-query-rerank.jsonl`, `results.json`, `rerank-results.json`,
  `missing-reasons.json`, `ingest-stats.json`, `manifest.json`, logs.

## Próximo legítimo (exige pré-registro novo; não ajustar neste lote)

1. Fusão ponderada/gating por tipo de query (peso da camada curta aprendido em
   qrels train/calib BEIR, nunca neste test selado) — o negativo de arguana
   mostra que peso igual é o problema, não a camada.
2. Rerank como etapa padrão do pipeline e estudante destilado com qrels train.
3. enwiki quando o download fechar e for verificado; dedup global já aceita.
