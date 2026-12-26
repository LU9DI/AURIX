# Aurix corpus máximo — dedup global, ingestão, BM25, baseline fresco selado (2026-12-25)

Pré-registro antes de pontuar. Sem download novo, sem custo, nenhum código baixado executado.

## Fontes elegíveis (licença verificada na frente corpus-maximo/ingestao)
- BEIR hotpotqa (CC BY-SA 4.0), dbpedia-entity (CC BY-SA 3.0), arguana (CC BY-SA 4.0)
- OpenAlex abstracts EN processados (CC0)
- SQuAD v2 train+dev artigos (CC BY-SA 4.0)
- Wikimedia completos: simplewiki, enwikibooks, enwikiquote, enwikiversity, enwikivoyage (CC BY-SA), enwikinews (CC BY 2.5)
- Docs técnicos markdown: mdn-content, kubernetes-website, rust-book, github-docs/content

## Quarentena / fora (NÃO ingerir, NÃO treinar)
- BEIR fever e nq: conflito de licença CC BY-SA vs CC BY-NC-SA — quarentena.
- Gutenberg: licença por obra não verificada item a item — fora desta rodada.
- enwiki/enwiktionary/enwikisource: download parcial em andamento — não tocar.
- MS MARCO, Stack Exchange, SciFact etc.: já excluídos em EXCLUDED.md.

## Dedup global
Hash SHA-256 do texto normalizado (NFKC, minúsculas, não-alfanumérico→espaço,
espaços colapsados) em sqlite compartilhado entre TODAS as fontes, ordem de
prioridade fixa declarada no script. Primeiro mantido vence; duplicados contam
por fonte e geram alias doc_id→doc_id mantido (para qrels BEIR).
Filtro: texto <200 chars fora; padrão de segredo/token fora; e-mail redigido.
Texto armazenado truncado em 20.000 chars; texto indexado truncado em 4.000 chars
(título + início), declarado.

## Split
Hash determinístico do tópico/título 80/10/10 train/calib/fresh, topic-disjunto
por construção dentro do corpus ingerido.

## Índice BM25
SQLite FTS5 (bm25() nativo), colunas title+text indexadas, doc_id/source/split
UNINDEXED. Índice é artefato local, share-alike marcado por registro nos shards.

## Baseline fresco selado
Queries dos qrels TEST originais BEIR (nunca treino): amostra determinística por
SHA-256(source:query_id) crescente — hotpotqa 300, dbpedia-entity 200 (de 400),
arguana 200. Arquivo selado com SHA-256 gravado ANTES de pontuar.
Consulta BM25 OR de até 32 termos únicos; arguana remove same-id.
Relevantes mapeados via alias de dedup; relevante ausente do corpus conta miss
e cobertura é reportada. Métricas: Recall@10 e Recall@30 (any-target), MRR@10.
Baseline é só BM25 puro sobre corpus global deduplicado — não é gate, não é
capacidade humana, queries BEIR em inglês.

## Emenda antes de pontuar (baseline inviável sem ela)
FTS5 BM25 OR com stopwords sobre 9M docs: >115s/query. Emenda declarada antes
de qualquer resultado: remover stopwords EN padrão, máx 16 termos, 4 workers
paralelos de leitura. Selo fresh inalterado (sha gravado antes).
