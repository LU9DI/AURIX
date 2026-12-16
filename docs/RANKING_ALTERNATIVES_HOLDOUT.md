# Alternativas de candidatos/ranking no holdout congelado (2026-12-16)

Continuação direta de `docs/BEIR_NFCORPUS_HOLDOUT.md`: o gargalo
medido era geração de candidatos (95/200 queries vazias sob AND),
não ordenação. Esta fatia mede relaxamento progressivo AND→OR e
as demais alternativas de ranking **no mesmo holdout congelado**
(200 queries, digest
`5b16553071afec64446b6e5553892286370da8ef6e963e3846bf511d8fd2deb0`,
3.633 documentos, arquivo oficial com MD5 publicado conferido).
As 123 queries restantes do teste **não foram tocadas**: ficam
reservadas para confirmar, uma única vez, uma variante
pré-registrada escolhida pelo mantenedor.

**Nada foi promovido.** O padrão continua `current` com busca
AND em `ContentIndex.search`; BM25 segue opt-in e **não**
promovido (o gate pré-registrado de ranking continua não
passado). Relaxamento de candidatos muda o conjunto de
resultados por construção, então o critério 4 (paridade) não se
aplica a ele: promover qualquer variante abaixo exige decisão
explícita do mantenedor e um gate próprio, não este documento.

## Método

`aurix/evaluation/ranking_alternatives.py` replica a semântica
lida de `aurix/content_index.py` (tokens com dobra de
acento/caixa, tf de título ×10, desempate por ordem de inserção,
escores current/idf/bm25) sem alterar o índice do produto; um
teste fixa os baselines AND contra o próprio `ContentIndex`, e a
replicação reproduziu exatamente os números registrados antes
(current 0,2109 / idf 0,2106 / bm25 0,2146, MRR 0,0400, top1
7/200, 95 vazias). Variantes declaradas como conjunto antes da
medição; os dois empilhamentos finais combinam vencedores
individuais e são **exploratórios** (delta otimista por seleção
no próprio holdout). Métricas: nDCG@10, MRR e top1 em grade-2
(sobre o top-100, como `ranking.evaluate`), queries vazias,
candidatos e latência medianos por query (locais, indicativos),
delta pareado vs `and_current` com bootstrap de 10.000
reamostragens, seed 20261216.

Diagnóstico das 95 vazias sob AND: 31 têm token fora do
vocabulário, 36 não têm coocorrência de todos os termos mas
teriam candidatos com n−1 termos, 28 nem com n−1. Ou seja, não é
um problema só: OOV, coocorrência estrita e queries longas
(67 queries de 1 token, 43 de 2, 90 de 3+) contribuem.

## Números (holdout de 200)

| variante | nDCG@10 | MRR g2 | top1 g2 | vazias | cand. med. | lat. med. | Δ vs and_current [IC95] | V/D/E |
|---|---|---|---|---|---|---|---|---|
| and_current (padrão) | 0,2109 | 0,0400 | 7 | 95 | 1 | 0,06 ms | — | — |
| and_idf | 0,2106 | 0,0400 | 7 | 95 | 1 | 0,08 ms | −0,0003 [−0,0017,+0,0010] | 5/4/191 |
| and_bm25 | 0,2146 | 0,0400 | 7 | 95 | 1 | 0,07 ms | +0,0037 [+0,0002,+0,0077] | 23/9/168 |
| or_current | 0,2247 | 0,0628 | 8 | 14 | 276 | 0,42 ms | +0,0138 [−0,0048,+0,0332] | 37/25/138 |
| or_idf | 0,3110 | 0,1342 | 20 | 14 | 276 | 0,76 ms | +0,1001 [+0,0751,+0,1271] | 64/7/129 |
| or_bm25 | 0,3165 | 0,1374 | 20 | 14 | 276 | 0,88 ms | +0,1056 [+0,0806,+0,1326] | 84/11/105 |
| or_bm25coord | 0,3116 | 0,1347 | 20 | 14 | 276 | 1,19 ms | +0,1007 [+0,0765,+0,1270] | 85/9/106 |
| or_bm25coord2 | 0,3037 | 0,1277 | 19 | 14 | 276 | 1,07 ms | +0,0928 [+0,0691,+0,1189] | 80/9/111 |
| partial_n-1_bm25 | 0,2532 | 0,0746 | 12 | 53 | 4 | 0,27 ms | +0,0423 [+0,0266,+0,0605] | 50/11/139 |
| partial_half_bm25 | 0,2975 | 0,1205 | 18 | 18 | 28 | 0,44 ms | +0,0865 [+0,0639,+0,1112] | 74/11/115 |
| partial_2_bm25 | 0,3017 | 0,1273 | 18 | 28 | 16 | 0,16 ms | +0,0908 [+0,0672,+0,1162] | 76/10/114 |
| fallback_or_bm25 | 0,3008 | 0,1356 | 20 | 14 | 16 | 0,19 ms | +0,0899 [+0,0658,+0,1159] | 73/9/118 |
| fallback_n-1_or_bm25 | 0,2889 | 0,1236 | 19 | 14 | 7 | 0,17 ms | +0,0780 [+0,0554,+0,1035] | 67/9/124 |
| drop_oov_and_bm25 | 0,2171 | 0,0400 | 7 | 89 | 1 | 0,07 ms | +0,0062 [+0,0015,+0,0119] | 25/9/166 |
| fallback_drop_common_bm25 | 0,2226 | 0,0400 | 7 | 85 | 1 | 0,08 ms | +0,0117 [+0,0026,+0,0247] | 26/9/165 |
| progressive_tier_current | 0,2797 | 0,1135 | 17 | 14 | 276 | 0,60 ms | +0,0688 [+0,0496,+0,0901] | 51/0/149 |
| progressive_tier_idf | 0,2916 | 0,1212 | 17 | 14 | 276 | 0,82 ms | +0,0807 [+0,0584,+0,1054] | 58/4/138 |
| progressive_tier_bm25 | 0,3018 | 0,1237 | 18 | 14 | 276 | 1,45 ms | +0,0909 [+0,0679,+0,1165] | 79/9/112 |
| progressive_until10_current | 0,2575 | 0,0921 | 13 | 14 | 25 | 0,27 ms | +0,0465 [+0,0261,+0,0683] | 47/15/138 |
| progressive_until10_bm25 | 0,3048 | 0,1286 | 19 | 14 | 25 | 0,59 ms | +0,0939 [+0,0701,+0,1205] | 79/11/110 |
| or_bm25_stop | 0,3193 | 0,1371 | 20 | 14 | 124 | 0,47 ms | +0,1084 [+0,0831,+0,1355] | 86/11/103 |
| and_bm25_stop | 0,2154 | 0,0413 | 7 | 93 | 1 | 0,03 ms | +0,0045 [+0,0008,+0,0087] | 24/9/167 |
| or_bm25_stem | 0,3262 | 0,1446 | 21 | 9 | 305 | 1,35 ms | +0,1152 [+0,0888,+0,1438] | 89/12/99 |
| and_bm25_stem | 0,2248 | 0,0450 | 8 | 86 | 1 | 0,07 ms | +0,0139 [+0,0031,+0,0280] | 30/10/160 |
| or_bm25_title1 | 0,3244 | 0,1495 | 23 | 14 | 276 | 1,79 ms | +0,1135 [+0,0876,+0,1412] | 87/11/102 |
| or_bm25_title3 | 0,3234 | 0,1438 | 21 | 14 | 276 | 1,18 ms | +0,1125 [+0,0869,+0,1403] | 84/11/105 |
| or_bm25_k09b04 | 0,3136 | 0,1362 | 19 | 14 | 276 | 1,33 ms | +0,1027 [+0,0778,+0,1298] | 84/10/106 |
| or_bm25_k20b10 | 0,3197 | 0,1384 | 21 | 14 | 276 | 1,05 ms | +0,1087 [+0,0827,+0,1368] | 84/13/103 |
| or_tfidf_cos | 0,3090 | 0,1219 | 17 | 14 | 276 | 0,67 ms | +0,0980 [+0,0729,+0,1251] | 80/14/106 |
| or_lm_dirichlet | 0,3155 | 0,1364 | 21 | 14 | 276 | 1,11 ms | +0,1045 [+0,0796,+0,1312] | 83/10/107 |
| or_rrf_cur_bm25 | 0,2812 | 0,0995 | 12 | 14 | 276 | 1,72 ms | +0,0703 [+0,0476,+0,0956] | 74/18/108 |
| or_bm25_phrase | 0,3132 | 0,1299 | 20 | 14 | 276 | 11,28 ms | +0,1023 [+0,0777,+0,1294] | 80/12/108 |
| or_bm25_prf | 0,3082 | 0,1134 | 14 | 14 | 276 | 5,39 ms | +0,0973 [+0,0668,+0,1298] | 85/28/87 |
| or_bm25_stop_stem_title1 (exploratório) | 0,3340 | 0,1582 | 25 | 9 | 154 | 0,45 ms | +0,1231 [+0,0958,+0,1524] | 90/12/98 |
| progressive_tier_bm25_stop_stem_title1 (exploratório) | 0,3189 | 0,1405 | 21 | 9 | 154 | 0,51 ms | +0,1080 [+0,0826,+0,1355] | 91/10/99 |

## Leitura honesta

- **Candidatos dominam ranking**: OR com qualquer ranking
  ponderado por raridade salta de ~0,21 para ~0,31; OR com
  `current` (tf bruto) só vai a 0,2247 com IC cruzando zero —
  relaxar sem ponderar raridade quase não ajuda. BM25 vs IDF em
  OR: 0,3165 vs 0,3110, diferença pequena diante dos ICs; isto
  **não** é evidência para promover BM25, é evidência de que o
  conjunto candidato era o gargalo.
- **Progressivo preserva precisão, perde um pouco de recall**:
  `progressive_tier_bm25` (tier AND primeiro, depois n−1, …)
  0,3018 e `progressive_until10_bm25` 0,3048, abaixo de OR puro
  0,3165 mas com comportamento mais conservador (exact matches
  nunca descem abaixo de matches parciais; until10 usa mediana
  de 25 candidatos contra 276 do OR). `fallback_or_bm25`
  0,3008 é o meio-termo mais simples: AND quando existe, OR só
  quando AND é vazio.
- **Hipóteses eliminadas neste holdout**: coordenação
  (coord/coord2 piores que BM25 puro em OR), RRF current+bm25
  (0,2812, o `current` fraco contamina a fusão), bônus de frase
  (0,3132 e ~13× a latência), PRF/Rocchio (0,3082, 28 derrotas,
  latência alta), TF-IDF cosseno e LM Dirichlet (competitivos,
  0,3090/0,3155, sem vantagem sobre BM25), parâmetros BM25
  k1/b alternativos (0,3136–0,3197, sensibilidade pequena, sem
  ajuste justificado), partial_n-1 sozinho (0,2532, ainda 53
  vazias), drop de OOV/termo comum sozinhos (+0,006/+0,012,
  insuficientes).
- **Sinais secundários reais mas menores**: stem leve reduz
  vazias para 9 e sobe OR para 0,3262; título ×1/×3 em vez de
  ×10 sobe para 0,3244/0,3234 (o ×10 atual parece excessivo
  neste corpus de abstracts); stopwords em OR: 0,3193 com
  metade dos candidatos e metade da latência. Cada um foi
  medido isolado; o empilhamento exploratório (0,3340) não deve
  ser lido como número confirmado.
- **Pooling**: união do top-10 de todas as variantes tem média
  de 25,8 documentos (9 pools vazios), 18,1% com julgamento
  positivo, recall do pool de 23,1% dos grade≥1 e 18,3% dos
  grade-2 — contra 3,0 documentos, 10,0% e 1,2% do pool AND
  anterior. Contribuições únicas grandes de PRF (849) e
  or_current (449) são volume sem qualidade correspondente
  (nDCG baixo), não evidência a favor. Documento no pool sem
  qrel continua **não julgado**, não irrelevante.
- **Dedup comportamental**: colapsar os 40 documentos duplicados
  (3.593 assinaturas únicas) com qrels remapeados por grade
  máxima move and_current 0,2109→0,2102, and_bm25
  0,2146→0,2138 e or_bm25 0,3165→0,3148. A conclusão não muda;
  duplicados continuam contados, não removidos.
- **Latência**: medianas locais sub-milissegundo a ~1,8 ms nas
  variantes OR simples neste corpus de 3,6 mil documentos;
  frase (11,3 ms) e PRF (5,4 ms) são as únicas caras. Escala
  maior exige medição própria; nada aqui é promessa de latência.

## Próximo passo testável (decisão do mantenedor/GPT)

Pré-registrar **uma** variante — sugestão pela evidência:
`progressive_until10_bm25` ou `fallback_or_bm25` se a prioridade
for comportamento conservador, `or_bm25_stop` se for qualidade
com custo baixo — e confirmá-la **uma vez** nas 123 queries
reservadas, com gate próprio (ex.: ΔnDCG@10 ≥ +0,01 vs
and_current com IC95 acima de zero, MRR/top1 sem piora, vazias
< 10%, latência mediana dentro do limite do critério 4). Só
depois dessa confirmação faz sentido discutir mudar a geração
de candidatos do produto — e mesmo assim BM25 continuaria
precisando do gate dele para virar padrão de ordenação.
Ideias testáveis seguintes, sem tocar nas 123: stem/stop/título
isolados em outro corpus público licenciado; expansão por
sinônimos de fonte licenciada; e medir latência em corpus
sintético de 10 mil documentos (limite do `ContentIndex`).
