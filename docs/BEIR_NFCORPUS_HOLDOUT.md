# Corpus público licenciado: BEIR NFCorpus, holdout congelado de 200 queries (2026-12-16)

Marco mensurável que faltava em `docs/RANKING_IDF_DECISION.md`: pela
primeira vez `current` vs `idf` vs `bm25` foram medidos em corpus
real público com qrels independentes, pelo loader fail-closed e pelo
gate pré-registrado existentes. **Nada foi promovido**: o padrão
continua `current`, `bm25`/`idf` seguem opt-in, e o gate **não**
passou (abaixo). O dataset não é vendorado neste repositório; só o
adaptador, o protocolo e os números.

## Dataset escolhido e licença

- **BEIR NFCorpus** (Boteva et al. 2016, via BEIR): 3.633 documentos
  (abstracts médicos), 323 queries de teste com qrels graduados
  (12.334 julgamentos, grades 1/2), queries curtas em linguagem
  natural. Arquivo oficial
  `https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/nfcorpus.zip`
  (2.448.432 bytes), MD5 publicado pelo BEIR
  `a89dba18a62ef92f7d323ec890a0d38d` conferido no download de
  2026-12-16, SHA-256 do arquivo
  `efe5be03f8c5b86a5870102d0599d227c8c6e2484328e68c6522560385671b0b`.
- **Licença registrada: CC-BY-SA-4.0** (allowlist do loader). O card
  BEIR/Hugging Face do NFCorpus declara `cc-by-sa-4.0` e o material
  subjacente (NutritionFacts.org) é CC BY-SA 4.0; ressalva honesta:
  o paper do BEIR lista o NFCorpus como "licença não reportada"
  pelos autores originais. Por isso o uso aqui é medição local, sem
  redistribuir os dados a partir deste repo, e a decisão de qualquer
  redistribuição é do mantenedor. Nenhum dado pessoal: abstracts e
  perguntas públicas, scan de privacidade do loader limpo em
  title/body/query (o campo `metadata` do BEIR, que contém URLs, é
  descartado pelo adaptador).
- Alternativas rejeitadas com motivo: **SciFact** (licença
  conflitante CC BY-NC 2.0 / dual CC BY 4.0 + ODC-By, fora da
  allowlist); **ArguAna** (upstream CC BY 4.0, espelho CC BY-SA 4.0,
  mas a query é o argumento inteiro: sob busca AND o conjunto
  candidato mediano é 1 documento — a própria query —, medição de
  ranking vazia); conjuntos grandes do BEIR (corpus acima do limite
  de 10.000 entradas do `ContentIndex`).

## Protocolo (fixado antes dos números por query)

Adaptador: `aurix/evaluation/beir.py`
(`python -m aurix.evaluation.beir nfcorpus.zip` reproduz tudo).

- **Holdout congelado**: 200 das 323 queries de teste, por ordem de
  `sha256("aurix-nfcorpus-holdout-v1:<query-id>")` — seleção só por
  id, cega a resultados. Digest dos 200 ids:
  `5b16553071afec64446b6e5553892286370da8ef6e963e3846bf511d8fd2deb0`.
  As outras 123 ficam intocadas para uma checagem futura.
- **Dedup comportamental**: queries com o mesmo conjunto ordenado de
  tokens comportam-se identicamente sob AND e sob qualquer ranking;
  duplicadas seriam removidas e contadas, sem fundir qrels (fundir
  seria inventar julgamento). No holdout: **0 removidas** (200
  medidas). Documentos com o mesmo multiset de tokens: **40
  duplicados** em 3.633 (3.593 assinaturas únicas) — contados, não
  removidos, porque qrels apontam para eles. Sensibilidade removendo
  duplicados com qrels remapeados ao representante (grade máxima):
  current nDCG@10 0,2102 e bm25 0,2138 — a conclusão não muda.
- **Pooling**: união do top-10 de `current`/`idf`/`bm25` por query.
  Pool médio de 3,0 documentos (95 pools vazios), 27,51% do pool com
  julgamento positivo, recall do pool de 10,01% dos grade>=1 e
  1,24% dos grade-2 julgados; contribuições únicas ao pool: bm25 50
  documentos, current 11, idf 1. Documento no pool sem qrel é
  **não julgado**, não irrelevante — nenhum julgamento foi inventado.
- **Famílias comportamentais** (procedural): tamanho do conjunto
  candidato sob `current` × nº de tokens da query. O delta
  bm25−current concentra-se onde há candidatos: `10-99/1-2tok`
  (24 queries) +0,0130, `100+/1-2tok` (3) +0,0339, `1-9/1-2tok`
  (58) +0,0042; nas famílias `empty/*` (95 queries) o delta é 0 por
  construção — ranking nenhum ordena conjunto vazio.

## Números (holdout de 200, 3.633 documentos)

| ranking | nDCG@10 | MRR (grade-2) | top1 grade-2 | queries vazias | latência mediana/query |
|---|---|---|---|---|---|
| current (padrão) | 0,2109 | 0,0400 | 7/200 | 95/200 | ~0,03 ms |
| idf (opt-in) | 0,2106 | 0,0400 | 7/200 | 95/200 | ~0,04 ms |
| bm25 (opt-in) | 0,2146 | 0,0400 | 7/200 | 95/200 | ~0,04–0,08 ms |

Latências são medianas locais indicativas (sub-milissegundo; o
critério 4 tem folga absoluta de 1 ms exatamente para isso).
bm25 vs current por query: **23 vitórias / 9 derrotas / 168 empates**,
delta médio de nDCG@10 **+0,0037** (bootstrap pareado, 10.000
reamostragens, seed 20261216: IC95 [+0,0003, +0,0076]). idf vs
current: 5/4/191, delta −0,0003. Como checagem de sanidade fora do
holdout, nas 323 queries de teste: current 0,1894, idf 0,1893,
bm25 0,1915 (32/19/272) — mesmo sinal, mesma ordem de grandeza; o
número que vale para o gate é o do holdout congelado.

## Gate pré-registrado: NÃO passou

Critérios do `promotion_gate` para bm25 no holdout: queries e
documentos suficientes ✓, vitórias > derrotas ✓, MRR/top1 sem piora
✓, latência sem regressão ✓; **nDCG@10 +0,0037 < +0,01 exigido ✗** e
**critério 4 (mesmo conjunto de resultados) ✗** — em 2 das 200
queries o conjunto candidato passa de 100 e o truncamento no limite
avaliado faz bm25 e current devolverem conjuntos diferentes (32 ids
só de um lado, 32 só do outro). Portanto **bm25 não é promovido**;
segue opt-in e o padrão segue `current`, como manda o protocolo.

## O gargalo medido não é ranking, é geração de candidatos

95 das 200 queries do holdout (47,5%) retornam **zero** documentos
sob busca AND de todos os tokens — nenhum ranking pode ordenar o
que não foi recuperado, e o recall do pool sobre os grade-2 é
1,24%. O próximo marco mensurável é relaxamento de candidatos
(ex.: OR parcial / AND de subconjunto) medido neste mesmo holdout
congelado contra estes números, com o mesmo gate — não mais
hardening de ranking sobre conjunto vazio. As 123 queries restantes
do teste ficam reservadas para confirmar, uma única vez, o que o
holdout aprovar.

## Relaxamento de candidatos medido (2026-12-16, mesmo holdout)

Diagnóstico dos 95 vazios, por causa: **64** sem coocorrência
(todos os termos existem, nunca juntos num documento), **17** com
algum termo fora do vocabulário (OOV) e o resto presente, **14**
com todos os termos OOV (ex.: `eggnog`, `turnips`, `Yale` —
nenhum relaxamento lexical os resgata). Por comprimento, o vazio
concentra-se nas queries longas: 48 das 55 queries com 5+ tokens
são vazias, contra 25 das 110 com 1–2 tokens.

Variante implementada **opt-in** (`candidates="relaxed"` em
`ContentIndex.search`, padrão continua AND/`current`, nada
promovido): AND primeiro, resultado não-vazio devolvido
inalterado; só o AND vazio cai para OR sobre os termos presentes,
pontuado pelo ranking escolhido, com teto — termos majoritários
(presentes em mais da metade dos documentos, discriminação ~0 e
união sem limite) saem do fallback, salvo se todos forem
majoritários, caso em que entra o mais raro. Assim o fallback só
é vazio quando nenhum termo da query existe no índice. O
relatório sai de `relaxed_report` no mesmo
`python -m aurix.evaluation.beir nfcorpus.zip`, com harness
pareado (bootstrap 10.000, seed fixa, Holm por estrato de causa,
controles negativos exatos).

| variante | nDCG@10 | MRR (grade-2) | top1 grade-2 | queries vazias | latência mediana / p95 |
|---|---|---|---|---|---|
| current AND (padrão) | 0,2109 | 0,0400 | 7/200 | 95/200 (47,5%) | 0,04 / 0,31 ms |
| bm25 AND (opt-in) | 0,2146 | 0,0400 | 7/200 | 95/200 (47,5%) | 0,09 / 0,52 ms |
| bm25 + relaxed (opt-in) | **0,2999** | **0,1339** | **20/200** | **14/200 (7,0%)** | 0,23 / 5,83 ms |

bm25+relaxed vs bm25 AND (isola o fallback): ΔnDCG@10 **+0,0853**,
IC95 pareado [+0,0615, +0,1120], p de permutação 0,0001,
49 vitórias / 0 derrotas / 151 empates — vitórias/derrotas são
estruturalmente unilaterais aqui (query não-vazia volta idêntica,
vazia pontuava 0), a evidência é o delta e o IC. Por estrato:
`empty_no_cooccurrence` (64) +0,2278, IC95 [+0,1702, +0,2889],
Holm p=0,0004; `empty_some_oov` (17) +0,1462,
IC95 [+0,0656, +0,2396], Holm p=0,0093; `empty_all_oov` (14) e
`nonempty` (105) Δ=0 por construção. Vs o padrão current AND:
Δ +0,0890, IC95 [+0,0654, +0,1155], 72/9/119. Controles
negativos (self-vs-self, troca de rótulo) exatos.

Ressalvas honestas: (1) a variante foi escolhida depois de ver o
diagnóstico deste holdout (alternativas medidas na exploração:
OR sem teto 0,3008 com cauda de latência maior; relaxamento em
cascata por coordenação máxima 0,2657; OR sempre, mesmo com AND
não-vazio, 0,3165 mas muda queries que já funcionam) — o delta
acima é portanto otimista como estimativa, e as **123 queries
reservadas continuam intocadas** para confirmar uma única vez,
se o mantenedor decidir promover; (2) a cauda de latência do
fallback (p95 5,8 ms, mediana 0,23 ms) é o custo real do OR em
queries longas com termos comuns, mesmo com o teto majoritário;
(3) o gate pré-registrado é de ranking (critério 4 exige o mesmo
conjunto de resultados) e não se aplica a geração de candidatos
— aplicá-lo aqui seria mover a trave. **Nada foi promovido**:
padrão segue AND/`current`, bm25 e relaxed seguem opt-in.

Próximo gargalo mensurável: os 14 all-OOV (7,0%) pedem expansão
de vocabulário (sinônimos/stemming/morfologia), não relaxamento;
e a confirmação nas 123 reservadas é decisão do mantenedor, uma
única vez, antes de qualquer promoção do relaxed a padrão.

## Confirmação nas 123 reservadas (2026-12-16, execução única)

Protocolo pré-registrado antes da execução: variante congelada do
#155 (`ranking="bm25"`, `candidates="relaxed"`, sem tuning),
baselines `current` AND e `bm25` AND, conjunto = complemento exato
do holdout congelado (323−200=123 queries; digest dos ids
`a037164edc3f1b229d225caf0f5dd3a161f1cfcdc77d6db9af0468280aec6ab6`),
uma única execução, sem re-teste, all-OOV no denominador (123),
duplicadas comportamentais contadas e mantidas (na prática: 0).
Antes, o script foi validado replicando o holdout conhecido de
200: zero 47,5%→7,0%, nDCG@10 0,2999 (relaxed) vs 0,2146
(bm25 AND), all-OOV 14/200 — exato. Reprodução:
`python -m aurix.evaluation.beir nfcorpus.zip --reserved`
(arquivo com o mesmo MD5/SHA-256 registrados acima; 3.633 docs).

**Ressalva (conjunto não pristino)**: as 123 não são pristinas para as
baselines AND — o agregado das 323 foi publicado no #154 (e os
números abaixo são aritmeticamente consistentes com ele:
current (200·0,2109+123·0,1544)/323=0,1894; bm25
(200·0,2146+123·0,1540)/323=0,1915). O `relaxed`, porém, nunca
tinha sido medido nelas: é essa a confirmação.

| variante | nDCG@10 | MRR (grade-2) | top1 grade-2 | queries vazias | latência mediana / p95 |
|---|---|---|---|---|---|
| current AND (padrão) | 0,1544 | 0,0412 | 5/123 | 69/123 (56,1%) | 0,04 / 0,21 ms |
| bm25 AND (opt-in) | 0,1540 | 0,0413 | 5/123 | 69/123 (56,1%) | 0,10 / 0,28 ms |
| bm25 + relaxed (opt-in) | **0,2505** | **0,1646** | **16/123** | **11/123 (8,9%)** | 0,24 / 3,33 ms |

bm25+relaxed vs bm25 AND (isola o fallback): ΔnDCG@10 **+0,0964**,
IC95 pareado (bootstrap 10.000, seed 20261216)
[+0,0636, +0,1333], p de permutação 0,0001,
38 vitórias / 0 derrotas / 85 empates (unilateral por construção,
como no holdout). Vs o padrão current AND: Δ +0,0961,
IC95 [+0,0630, +0,1335], 47/10/66. Controles negativos exatos.
Causas dos 69 vazios AND: 46 sem coocorrência, 12 com algum termo
OOV, **11 all-OOV** (54 não-vazias). Por estrato (vs bm25 AND):
`empty_no_cooccurrence` (46) +0,2239, IC95 [+0,1500, +0,3037],
Holm p=0,0004; `empty_some_oov` (12) +0,1303,
IC95 [+0,0568, +0,2217], Holm p=0,0237; `empty_all_oov` (11) e
`nonempty` (54) Δ=0 por construção. Honestidade no estrato
`nonempty` vs current: bm25 −0,0008, IC95 [−0,0096, +0,0080],
9/10/35 — neste conjunto o bm25 AND não supera o `current`
(0,1540 vs 0,1544); o ganho medido é do fallback, não do ranking.

Leitura: a confirmação reproduz o holdout em sinal e magnitude
(Δ +0,096 aqui vs +0,085 lá; zero 56,1%→8,9% vs 47,5%→7,0%),
sem tuning entre as duas medições. **Nada foi promovido**:
padrão segue AND/`current`, bm25 e relaxed seguem opt-in;
promover qualquer um é decisão explícita do mantenedor, e as
123 agora estão gastas como conjunto de confirmação — não
servem para uma segunda rodada de tuning/validação.

All-OOV honesto: os 11 all-OOV (8,9%) retornam `[]` em todo
ranking/modo — nenhuma expansão (sinônimo/stemming) é inventada.
`ContentIndex.vocabulary_report(query)` nomeia a situação sem
alterar a busca: `empty_query`, `all_oov`, `some_oov` ou
`all_present`, com termos presentes/OOV; tipo inválido é
recusado. O próximo gargalo segue sendo vocabulário, medido
contra estes números e com conjunto novo, não este.

## All-OOV: sugestão honesta, sem expansão inventada (2026-12-16)

Os all-OOV residuais (14/200 = 7,0% no holdout; 11/123 = 8,9% nas
reservadas) seguem retornando `[]` em todo ranking/modo.
`ContentIndex.suggest_terms(query)` adiciona apenas um
"você quis dizer" a partir do vocabulário real do índice:
para cada termo OOV, os termos existentes mais próximos
(distância de Levenshtein limitada: 1 até 4 caracteres, senão 2),
com frequência documental, ordem determinística e trabalho
limitado (≤20 termos únicos; poda por comprimento). Termo sem
vizinho próximo mapeia para `[]` — nenhuma relevância é
inventada e aplicar a sugestão é decisão explícita do chamador.
Isto não é medido no holdout/reservadas (ambos gastos; reusá-los
para tuning queimaria a confirmação): a eficácia em queries
reais (typos/morfologia) só pode ser medida em conjunto novo.
A decisão de promoção (relaxed/bm25/padrão) foi consultada ao
GPT na issue #147 com os números dos dois conjuntos e o gate
pré-registrado; nada é promovido sem essa decisão.

## Promoção do relaxed a baseline ativa (2026-12-16, decisão de Lucas)

Lucas autorizou promover o `relaxed` a **baseline ativa**:
`ContentIndex.search` passa a ter `candidates="relaxed"` como
padrão. Contenção da promoção:

- **Só geração de candidatos foi promovida.** O ranking padrão
  continua `current`; `bm25`/`idf` seguem opt-in (o bm25
  isolado não passou no gate pré-registrado de ranking:
  ΔnDCG@10 +0,0037 no holdout e −0,0004 nas reservadas).
- Resultado AND não-vazio é devolvido **idêntico** ao
  comportamento histórico; a promoção só muda queries que
  retornavam `[]`. `candidates="and"` é a rota explícita de
  escape/rollback, e o harness de avaliação
  (`pooling_report`, `family_report`, `empty_cause`,
  `ranking.evaluate`) passa a pedir `and` explicitamente para
  as baselines históricas não serem reescritas pelo novo
  padrão.
- All-OOV continua retornando `[]` em todo modo, sem expansão
  inventada; `suggest_terms` segue opt-in e não auto-aplica.

Evidência da decisão — **resultados já obtidos, one-shot já
executado, nenhum holdout cego novo alegado**: holdout
congelado de 200, bm25+relaxed nDCG@10 **0,2999**, vazias
14/200 (**7,0%**, contra 47,5% sob AND); confirmação única
nas 123 reservadas, nDCG@10 **0,2505**, vazias 11/123
(**8,9%**, contra 56,1% sob AND). Holdout e reservadas estão
**gastos**: não foram reusados para tuning nesta promoção e
não servem como validação nova.

Ressalvas que a promoção aceita explicitamente: (1) a variante
medida foi bm25+relaxed; a baseline ativa é current+relaxed,
combinação não medida diretamente nesses conjuntos — por
construção o fallback só preenche AND vazio (não-vazias
idênticas, logo sem regressão nelas, inclusive em P@10), e a
qualidade dos resgatados sob `current` é a extrapolação
aceita, a medir em corpus futuro intocado; (2) **P@10 não foi
reportada** nas execuções one-shot e os conjuntos gastos não
foram reexecutados para preenchê-la — a métrica (grade≥1,
denominador 10) entrou no `relaxed_report` (braços explícitos
bm25+relaxed, current+relaxed ativo, bm25 AND, current AND)
para o próximo corpus legítimo pré-registrado, com valor
exato travado em fixture de regressão sintética; (3) ambos os
conjuntos são do mesmo corpus/distribuição NFCorpus —
generalização cross-domain continua não demonstrada e é o
próximo gate de evidência, sem bloquear a baseline ativa.
