# Aurix — camada de curtos (50–199 chars) + pipeline além-BM25 sobre 9,04M (pré-registro)

Data: 2026-12-25 (noite, America/Sao_Paulo). Pré-registrado ANTES de qualquer
medição nova desta rodada. Trabalho local CPU, custo zero, sem deletar/mover
nada, sem deploy, sem download novo (só fontes já baixadas em
`workspace/aurix-corpus-maximo/`), nenhum código baixado executado.

## Contexto congelado (não remediar, não afrouxar)

- Corpus principal: `workspace/aurix-corpus-maximo-ingestao/` — 9.037.155 docs
  únicos de 14.874.605 vistos, dedup global SHA-256 texto normalizado,
  BM25 FTS5. Filtro curtos <200 chars removeu 5.031.983.
- Baseline fresco selado BM25 puro (mesmo lote desta rodada, sem reselecionar):
  700 queries qrels TEST BEIR (hotpotqa 300, dbpedia-entity 200, arguana 200),
  selo `fresh-sealed.json` SHA-256
  `11746db9d23b86672fbb3d12dae5675c3e716e28b8f9c19ef878a7104ef814eb`
  (verificado nesta rodada antes de pontuar). Recall@10 451/700 (64,4%),
  Recall@30 513/700 (73,3%); hotpotqa 241/300 (80,3%), dbpedia 134/200 (67,0%),
  arguana 76/200 (38,0%). Cobertura de relevantes: hotpotqa 492/600 (82,0%),
  dbpedia 5.715/7.766 (73,6%), arguana 193/200 (96,5%); pooled 6.400/8.566 (74,7%).
- Gate formal Aurix segue FAIL, held-out 600 trancado, meta 144/180 não
  atingida. Esta rodada NÃO é gate, NÃO treina no test, NÃO seleciona por test
  (fusão e rerank têm fórmula fixa abaixo, sem ajuste após ver resultado).

## Hipótese

Camada separada de documentos curtos (50 ≤ len(texto limpo) < 200 chars),
reingerida das mesmas fontes licenciadas, deduplicada globalmente contra os
9,04M existentes e entre si, recupera cobertura de relevantes perdida pelo
filtro <200 sem derrubar a precisão do BM25 fundido (9M + curtos).

## Fontes elegíveis (idênticas à ingestão principal, mesma ordem de prioridade)

1. wikimedia-simplewiki, enwikibooks, enwikiquote, enwikiversity,
   enwikivoyage (CC BY-SA 4.0, share-alike), enwikinews (CC BY 2.5)
2. beir-hotpotqa (CC BY-SA 4.0), beir-dbpedia-entity (CC BY-SA 3.0),
   beir-arguana (CC BY-SA 4.0) — share-alike
3. openalex (CC0 1.0)
4. squad (CC BY-SA 4.0, share-alike)
5. docs-mdn (CC BY-SA 2.5, share-alike), docs-kubernetes (CC BY 4.0),
   docs-rust-book (MIT/Apache-2.0), docs-github (CC BY 4.0)

Quarentena/fora (NÃO ingerir, NÃO treinar): BEIR fever e nq (conflito
CC BY-SA vs CC BY-NC-SA), Gutenberg (licença por obra não verificada),
Stack Exchange, MS MARCO e demais de `EXCLUDED.md`, enwiki/enwiktionary/
enwikisource parciais (não tocar; só registrar estado verificável local).

## Regras de ingestão dos curtos (fixas)

- Mesmo parsing/limpeza da ingestão principal (`run.py` original: wikitext
  clean, clean com redação de e-mail, truncamentos idênticos onde aplicável).
- Elegível: 50 ≤ len(texto limpo) < 200. Abaixo de 50: fora (contado).
  ≥200: fora desta camada (contado como `longo_ja_camada_principal` quando
  visto; não reingerir).
- Filtro segredo/PII: mesmo padrão de segredo da ingestão principal
  (importado do script original, sem reinterpretar) + redação de e-mail no
  clean. Segredo detectado ⇒ fora, contado por fonte.
- Dedup global: SHA-256 do texto normalizado (NFKC, minúsculas,
  não-alfanumérico→espaço, espaços colapsados) de `title + ' ' + text`,
  idêntico ao principal. Contra: (a) tabela `dedup` dos 9,04M (leitura
  somente, `mode=ro`, corpus principal nunca modificado) e (b) curtos já
  mantidos nesta rodada, na ordem de prioridade acima. Primeiro mantido vence.
- Alias: para docs BEIR duplicados, gravar alias doc_id→kept_id (kept pode
  estar na camada principal ou na de curtos), para cobertura/qrels.
- Share-alike e licença marcados em cada registro dos shards de curtos;
  split hash de tópico 80/10/10 igual ao principal.
- Contagens por fonte: vistos, mantidos, dup_contra_9m, dup_entre_curtos,
  curto_demais (<50), longo (≥200), segredo. Denominadores declarados no
  REPORT com fechamento aritmético por fonte.

## Índice e medição (mesmo lote selado 700, sem reselecionar)

- Índice separado FTS5 BM25 só-curtos (title+text, mesmo truncamento de
  indexação do principal; curtos têm <200 chars de texto, título integral).
- Consulta idêntica ao baseline: termos únicos da query, stopwords EN
  removidas (mesma lista), máx. 16 termos, OR, `bm25(fts)`. Arguana: remove
  same-id (`beir-arguana:<query_id>`) da lista antes de cortar.
- Três listas por query, candidatos top-100 por camada:
  A) BM25 só 9M (recomputado top-100; top-10/30 deve reproduzir o baseline
     451/513 — divergência é achado a reportar, não a corrigir em silêncio);
  B) BM25 só curtos;
  C) fundido 9M+curtos por Reciprocal Rank Fusion, k=60:
     score(doc) = Σ_camadas 1/(60 + rank_na_camada), rank 1-based dentro do
     top-100 de cada camada; empate desfeito por doc_id crescente.
     Fusão declarada aqui, antes de medir; nenhuma outra fusão será testada
     nesta rodada para escolher a melhor no test.
- Métricas pareadas por conjunto (hotpotqa n=300, dbpedia n=200, arguana
  n=200, pooled n=700): Recall@10 e Recall@30 any-target (≥1 relevante
  alias-mapeado na lista), MRR@10, cobertura de relevantes antes/depois
  (denominadores: 600 / 7.766 / 200 / 8.566), latência por query por camada
  (mediana e p95, tempo de parede por query com workers declarados).
- Relevante ausente das duas camadas conta miss. Cobertura depois =
  relevante cujo alias/kept existe em 9M ∪ curtos.

## Critérios PASS/FAIL da camada de curtos (fixos, antes de medir)

PASS somente se TODOS:
1. Cobertura pooled de relevantes sobe ≥5,0 pontos percentuais
   (de 6.400/8.566=74,7% para ≥6.829/8.566).
2. Recall@10 fundido pooled ≥465/700 (baseline 451 +14; +2,0 pp).
3. Recall@30 fundido pooled ≥520/700 (baseline 513 +7; +1,0 pp).
4. Nenhum conjunto cai mais de 2,0 pp em Recall@10 fundido vs baseline
   (hotpotqa ≥235/300, dbpedia ≥130/200, arguana ≥72/200).
FAIL caso contrário, com o critério que falhou nomeado. Resultado negativo
tem o mesmo destaque que positivo. Sem afrouxar limiar depois de medir.

## Pipeline além-BM25 (rerank local, fórmula fixa)

- Sinal: TF-IDF de caracteres + palavras implementado localmente em Python
  puro (sem sklearn/sentence-transformers no ambiente e sem download pesado;
  MiniLM só se já em cache local — verificar e declarar; ausência não é
  bloqueio porque o sinal char/palavra é o pré-registrado).
- Triagem rápida primeiro: viabilidade/tempo medidos em fatia determinística
  de 70 queries (todas as 10ª do lote selado, só para tempo, sem usar acerto
  da fatia para ajustar fórmula). Completo (700) roda se o tempo extrapolado
  for razoável em CPU local (≤30 min); senão declarar inviável com número.
- Rerank dos top-50 da lista fundida C. Para cada query:
  texto do doc = título + texto indexado (o que o FTS guarda; curtos integrais).
  - char: n-gramas de caracteres 3–5 sobre texto normalizado (minúsculas,
    espaços colapsados), TF sublinear (1+log tf), IDF calculado só sobre o
    conjunto candidato da query (não supervisionado, sem test labels),
    cosseno query×doc.
  - palavra: tokens [a-z0-9]+ sem stopwords (mesma lista), TF sublinear,
    IDF sobre candidatos, cosseno query×doc.
  - score_rerank = 0,6·cosseno_char + 0,4·cosseno_palavra.
  - score_final = 0,7·score_rerank + 0,3·(1 − (rank_fundido−1)/50).
  - Empate: doc_id crescente. Posições 51–100 da fundida inalteradas.
- PASS do rerank (separado do PASS dos curtos): Recall@10 rerank pooled
  ≥ fundido +7 (≥+1,0 pp) E nenhum conjunto cai >2,0 pp vs fundido.
  FAIL caso contrário. Fórmula não é ajustada após ver resultado; variantes
  futuras exigem pré-registro novo e lote não usado para seleção.

## Emendas

Qualquer emenda necessária (inviabilidade técnica, tempo, memória) é declarada
no REPORT com data/hora e motivo, ANTES de pontuar o que ela afeta, ou o
resultado afetado é marcado exploratório. Selo 700 nunca muda.

## Artefatos

`workspace/aurix-curtos-pipeline-9m/`: PREREG.md (este), REPORT.md,
manifest.json, scripts reproduzíveis (ingestão, medição, rerank), shards de
curtos, sqlite da camada de curtos, resultados pareados por query (JSON).
Nada deletado/movido; corpus principal somente leitura.
