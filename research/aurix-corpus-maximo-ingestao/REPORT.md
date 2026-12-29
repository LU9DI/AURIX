# Aurix corpus máximo — dedup global, ingestão, BM25, baseline fresco selado (2026-12-25)

**9.037.155 documentos únicos mantidos** de 14.874.605 vistos, com dedup global
por SHA-256 do texto normalizado entre todas as fontes. Índice BM25 FTS5 sobre
o corpus inteiro. Baseline fresco selado BM25 puro: **Recall@10 451/700 (64,4%),
Recall@30 513/700 (73,3%)**. Sem download novo, sem custo, nenhum código
baixado executado, licença em quarentena fora.

## Por fonte (vistos / mantidos / dup global / curtos <200 / segredo)
| fonte | vistos | mantidos | dup | curtos | segredo |
|---|---:|---:|---:|---:|---:|
| wikimedia-simplewiki | 287.013 | 253.041 | 0 | 24.601 | 9.371 |
| wikimedia-enwikibooks | 91.018 | 74.407 | 12 | 11.432 | 5.167 |
| wikimedia-enwikiquote | 75.608 | 63.277 | 0 | 2.355 | 9.976 |
| wikimedia-enwikiversity | 54.526 | 43.235 | 25 | 9.346 | 1.920 |
| wikimedia-enwikivoyage | 35.003 | 33.072 | 0 | 1.183 | 748 |
| wikimedia-enwikinews | 22.366 | 20.191 | 0 | 143 | 2.032 |
| beir-hotpotqa | 5.233.329 | 2.816.016 | 22 | 2.390.266 | 27.025 |
| beir-dbpedia-entity | 4.635.922 | 2.471.158 | **676.527** | 1.460.311 | 27.926 |
| beir-arguana | 8.674 | 8.400 | 52 | 43 | 179 |
| openalex | 4.389.132 | 3.214.590 | 12.285 | 1.131.897 | 30.360 |
| squad | 20.239 | 19.493 | 30 | 306 | 410 |
| docs-mdn | 14.829 | 14.527 | 0 | 3 | 299 |
| docs-kubernetes | 2.610 | 2.122 | 0 | 77 | 411 |
| docs-rust-book | 477 | 461 | 0 | 2 | 14 |
| docs-github | 3.859 | 3.165 | 0 | 18 | 676 |
| **total** | **14.874.605** | **9.037.155** | **688.953** | **5.031.983** | **116.514** |

Dedup global provou valor: DBpedia perdeu 676.527 duplicados exatos contra
HotpotQA/Wikimedia já ingeridos. Alias doc_id→mantido gravado para qrels BEIR.

## Quarentena e fora
- **BEIR fever e nq NÃO ingeridos** (conflito CC BY-SA vs CC BY-NC-SA).
- Gutenberg fora (licença por obra não verificada item a item).
- enwiki/enwiktionary/enwikisource fora (download parcial, não tocados).
- Share-alike marcado em cada registro dos shards; atribuição obrigatória.

## Artefatos
- `docs-00000..00037.jsonl.gz` (250k docs/shard) + `docs-00029-salvaged.jsonl.gz`
- `corpus.sqlite` (18GB total da pasta): FTS5 BM25 (título+texto truncado
  4.000 chars), tabelas dedup/alias. Texto armazenado truncado 20.000 chars.
- Split hash de tópico 80/10/10 em cada registro.
- `manifest.json`, `stats.json`, `PREREG.md`, `run.py`, `resume.py`, `baseline2.py`

## Incidente declarado
Restart do serviço matou `run.py` durante OpenAlex (1.470.000 já mantidos).
Retomada via `resume.py`: dedup existente impediu reinserção; stats brutos do
OpenAlex na retomada contam pré-queda como dup — tabela acima já corrigida
(mantidos 3.214.590, dup real 12.285, fecha com vistos). Shard 29 truncado;
10.562 linhas legíveis salvas em `docs-00029-salvaged.jsonl.gz`, original
mantido. Docs do shard 29 estão no FTS; uma cauda de até ~10k docs pode estar
no FTS sem linha íntegra no shard.

## Baseline fresco selado (BM25 puro, corpus global 9,04M)
Selo `fresh-sealed.json` SHA-256 `11746db9…` gravado antes de pontuar:
700 queries dos qrels TEST BEIR (hotpotqa 300, dbpedia 200, arguana 200),
amostra determinística por hash. Emenda declarada antes de qualquer resultado:
stopwords removidas, máx 16 termos, 4 workers (FTS5 OR com stopwords era
>115s/query). Relevantes via alias de dedup; ausente conta miss.

| fonte | n | Recall@10 | Recall@30 | MRR@10 | cobertura relevantes |
|---|---:|---:|---:|---:|---:|
| hotpotqa | 300 | 241 (80,3%) | 254 (84,7%) | 0,587 | 492/600 (82,0%) |
| dbpedia-entity | 200 | 134 (67,0%) | 159 (79,5%) | 0,376 | 5.715/7.766 (73,6%) |
| arguana | 200 | 76 (38,0%) | 100 (50,0%) | 0,198 | 193/200 (96,5%) |
| **pooled** | **700** | **451 (64,4%)** | **513 (73,3%)** | — | — |

Leitura honesta: cobertura é o teto — filtro de curtos <200 chars removeu
2,39M abstracts HotpotQA e 1,46M DBpedia, e relevantes curtos viram miss
automático. Afrouxar o filtro de curtos é a alavanca óbvia seguinte, com
pré-registro novo. Filtro de segredo é conservador (palavra "secret/password"
em texto comum exclui; 116.514 docs). Baseline é BM25 inglês sobre corpus
público, não gate do Aurix nem capacidade em português.

## Próximo legítimo
1. Reingerir curtos (≥50 chars) como camada separada e remediar cobertura.
2. Ingerir enwiki quando download fechar (dedup global já pronto p/ ele).
3. Canal denso amostrado/GPU sobre este corpus; estudante com qrels train BEIR
   (test selado nunca treina).
