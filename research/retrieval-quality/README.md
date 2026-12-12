# Qualidade de retrieval medida (2026-12-11)

Origem: README Roadmap item 5 ("memória persistente + qualidade de retrieval
medida") e `docs/ARCHITECTURE.md` (vector search só após benchmark justificar).
Harness: `aurix/evaluation/retrieval_quality.py` (precision@k, recall@k, MRR,
hit@k sobre casos rotulados). Baseline medido aqui: ranker lexical
`retrieve_memories` sem embedder, 10 fatos sintéticos, 10 queries rotuladas,
k=3 — ver `results-2026-12-11.json`.

Limite honesto: casos sintéticos fáceis, rotulados por construção; medem o
harness e o baseline lexical, não qualidade em produção. Qualquer mudança
vetorial/híbrida futura deve bater estes números em casos mais difíceis
(paráfrases sem tokens compartilhados) antes de entrar.

## Casos difíceis + embedder hashing local (2026-12-11, passo executado)

O passo registrado acima foi executado (`run_hard.py`,
`results-hard-2026-12-11.json`): mesmo corpus de 10 fatos, k=3, 20 queries
em dois subconjuntos sem nenhum token exato compartilhado com o fato
relevante (conferido e registrado no JSON) — variantes morfológicas
(`expiring record purging` → fato do ttl) e paráfrases com sinônimos
(`stored notes removed once stale`). Candidato medido sob o mesmo
protocolo: híbrido com `HashingEmbedder` (`aurix/memory/hash_embedder.py`),
hashing com sinal de tokens + n-gramas de caractere (3–5), determinístico
(blake2b), CPU pura, sem modelo/tokens/GPU, peso lexical padrão 0,65.

| Subconjunto | Lexical R@3 / MRR / hit@3 | Híbrido hashing R@3 / MRR / hit@3 |
|---|---|---|
| Morfológico (10) | 0 / 0 / 0 | **1,0 / 1,0 / 1,0** (10/10 em rank 1) |
| Sinônimos (10) | 0 / 0 / 0 | 0,4 / 0,2 / 0,4 |

Leitura honesta: o lexical de token exato é cego aos dois subconjuntos
(0/20). O hashing resolve morfologia neste conjunto pequeno porque
n-gramas compartilham radicais — é similaridade de string, não semântica:
nos sinônimos, 4/10 hits vêm de acidentes de substring, não de
compreensão, e paráfrase de verdade continua exigindo um embedder
semântico local atrás do mesmo protocolo. O híbrido também devolve todo
candidato pontuado (sem corte de relevância), então P@3 fica no teto de
1/3 com um fato relevante por query. Não é alegação de qualidade em
produção: 10 fatos sintéticos rotulados por construção. Próximo passo
natural: casos derivados de memórias reais do próprio repo e um corte de
score mínimo no modo híbrido, medidos contra estes números.

## Corte de score mínimo no híbrido (2026-12-11, passo executado)

O corte registrado acima foi implementado como `min_score` opt-in em
`retrieve_memories` (default 0 = comportamento anterior, todo candidato
pontuado volta) e medido em `run_cutoff.py`
(`results-cutoff-2026-12-11.json`): mesmo corpus/casos difíceis, k=3, mais
5 queries negativas sem fato relevante no corpus (o caso de falso positivo
que o corte existe para evitar; sem corte, 15/15 resultados devolvidos são
lixo). Varredura do corte no híbrido hashing:

| min_score | Morfológico R@3/MRR | Sinônimos R@3/MRR | Falsos positivos (negativas) |
|---|---|---|---|
| 0 (sem corte) | 1,0 / 1,0 | 0,4 / 0,2 | 15/15 |
| 0,19 | 1,0 / 1,0 | 0,2 / 0,1 | 2/15 |
| **0,21** | **1,0 / 1,0** | 0 / 0 | **0/15** |
| 0,24 | 0,3 / 0,3 | 0 / 0 | 0/15 |

Leitura honesta: existe uma janela (0,21–0,22) onde o corte elimina todos
os falsos positivos negativos sem perder nenhum acerto morfológico, ao
custo dos 4 hits de sinônimo — que já eram acidentes de substring, não
semântica. O limiar foi ajustado e medido nos mesmos casos sintéticos, e
depende do embedder e do `lexical_weight` (o cosseno mapeado põe pares sem
relação perto de 0,5), por isso **não** virou default universal: quem
injeta um embedder calibra o próprio corte. Próximo passo continua sendo
casos derivados de memórias reais do próprio repo, medidos contra estes
números, antes de qualquer default mudar.

## Casos reais do próprio repo + janela de candidatos (2026-12-11, passo executado)

O passo registrado acima foi executado (`run_real.py`,
`results-real-2026-12-11.json`): corpus de 129 parágrafos verbatim do
`README.md` + `docs/ARCHITECTURE.md` + `docs/SAFETY.md` (90–600 chars, sem
código/tabela/título, deduplicados, ordem de arquivo) como registros de
memória, 21 queries de recall escritas à mão e ancoradas em frase verbatim
única (assert em runtime), k=3, mais as 5 queries negativas do corte.

Achado principal, anterior a qualquer ranking: `candidate_limit` documentado
vai até 500 (`--memory-candidates` 1–500), mas SQLite e Postgres capavam
`search(limit=...)` em 100 silenciosamente — `candidates500` era idêntico a
`candidates100` (14/21, R@3/MRR 0,667 nos dois modos) porque os 29 registros
mais antigos nunca entravam no ranking. Correção: cap dos dois backends
100 → 500, alinhado ao contrato documentado, com teste de regressão
(150 registros, fato mais antigo só alcançável com `candidate_limit=500`).

| Config (k=3, 21 casos) | R@3 | MRR | Falsos positivos (negativas) |
|---|---|---|---|
| Lexical, candidatos 100 | 0,667 | 0,667 | 3/15 |
| Lexical, candidatos 500 (pós-correção) | **1,0** | 0,976 | 3/15 |
| Híbrido hashing, candidatos 100 | 0,667 | 0,667 | 15/15 |
| Híbrido hashing, candidatos 500 | **1,0** | **1,0** | 15/15 |
| Híbrido 500, `min_score=0,21` | **1,0** | **1,0** | **3/15** |
| Híbrido 500, `min_score=0,30` | 1,0 | 1,0 | 3/15 |

Leitura honesta: o gargalo aqui era a janela de candidatos, não o ranking —
com a janela corrigida, lexical e híbrido acham 21/21 (queries com termos
compartilhados, escritas contra fatos conhecidos; não é recall de usuário
real nem paráfrase sem tokens). O corte 0,21 calibrado no sintético
generalizou neste conjunto sem perder acerto e cortou falsos positivos de
15/15 para 3/15 — mas não para 0/15 como no sintético, então continua
opt-in, sem virar default. Próximo passo natural: queries sem tokens
compartilhados sobre este mesmo corpus real (o regime onde o lexical é cego
e o hashing só resolve morfologia), antes de qualquer default mudar.

## Queries sem tokens compartilhados no corpus real (2026-12-11, passo executado)

O passo registrado acima foi executado (`run_real_paraphrase.py`,
`results-real-paraphrase-2026-12-11.json`): mesmo corpus de 129 parágrafos
e mesmas 21 âncoras do `run_real.py`, k=3, `candidate_limit=500`, mas cada
query é uma paráfrase com **zero tokens exatos compartilhados** com o
parágrafo relevante (assert em runtime com o tokenizador de produção).

| Config | R@3 | MRR | Falsos positivos (negativas) |
|---|---|---|---|
| Lexical | 0 | 0 | 3/15 |
| Híbrido hashing, `lexical_weight=0,65` (default) | 0,048 (1/21) | 0,016 | 15/15 |
| Híbrido, `lexical_weight=0,35` | 0,048 (1/21) | 0,024 | 15/15 |
| Híbrido, `lexical_weight=0,15` | 0,048 (1/21) | 0,024 | 15/15 |
| Híbrido 0,65, `min_score=0,21` | 0,048 (1/21) | 0,016 | 3/15 |
| Híbrido 0,15, `min_score=0,21` | 0,048 (1/21) | 0,024 | 15/15 |

Leitura honesta: no regime cego, o lexical é 0/21 por construção e o
hashing recupera só 1/21 — no corpus real, com parágrafos longos, os
n-gramas de caractere não repetem o 10/10 morfológico do sintético
(parágrafos curtos, um fato por registro). Baixar o `lexical_weight` não
cria recall novo, só reordena o único acerto; e o corte 0,21 só corta
falso positivo no peso default, porque com peso lexical baixo o cosseno
mapeado (~0,5 para pares sem relação) domina o score. Conclusão medida:
nenhum default muda — paráfrase sem tokens continua exigindo um embedder
semântico local atrás do mesmo protocolo, avaliado contra estes números
(1/21) e os do regime com tokens (21/21). Queries escritas pelo autor
contra fatos conhecidos; zero tokens é mais estrito que recall típico de
usuário, então isto é o limite do regime cego, não qualidade em produção.

### Ideia registrada (pesquisa externa, 2026-12-11): embeddings estáticos

Subordinada ao norte (sem tokens/GPU em runtime, benchmark honesto), a
candidata natural para o regime cego acima é embedding **estático**:
Model2Vec destila um sentence-transformer numa tabela de vetores por token
(PCA + ponderação Zipf); em runtime é lookup + média em CPU, sem forward
neural, modelo pequeno (~30 MB no potion-base-8M) e inferência ordens de
magnitude mais rápida que o professor. Fontes: blog do Hugging Face
<https://huggingface.co/blog/Pringled/model2vec> e o repositório citado
nele (MinishLab/model2vec). Ressalvas antes de qualquer adoção: (1) a
tabela é derivada de um modelo externo — proveniência, licença do
professor e tamanho viram dependência registrada, mesmo sem custo de
runtime; (2) sem contexto/ordem, qualidade abaixo do professor nos
benchmarks dos próprios autores; (3) só entra atrás do protocolo
`TextEmbedder` existente, medida contra os números desta página
(1/21 sem tokens, 21/21 com tokens, falsos positivos das negativas),
nunca como default presumido. Alternativa sem dado externo, LSA/PPMI
treinado no próprio corpus, não resolve este regime: palavra de paráfrase
fora do vocabulário do corpus continua sem vetor — registrado para não
repetir a tentativa sem corpus maior.

## Embeddings estáticos Model2Vec no corpus real (2026-12-11, passo executado)

A ideia registrada acima foi executada (`run_static.py`,
`results-static-2026-12-11.json`): loader puro-stdlib
`aurix/memory/static_embedder.py` (safetensors F32/F16/BF16 + WordPiece do
`tokenizer.json`, lookup + média + normalização, cache limitado; nenhum
download no runtime, nenhum peso no repo, nenhuma dependência nova) medido
com `minishlab/potion-base-8M` revisão
`bf8b056651a2c21b8d2565580b8569da283cab23` (MIT, destilado de
baai/bge-base-en-v1.5; SHA-256 dos arquivos no JSON; 30,2 MB + 0,68 MB de
tokenizer, 256 dims). Mesmo corpus/âncoras/k=3/candidatos=500 dos passos
anteriores, regimes com e sem tokens compartilhados na mesma rodada, com o
hashing como controle:

| Config | Sem tokens R@3/MRR | Com tokens R@3/MRR | Falsos positivos |
|---|---|---|---|
| Lexical | 0 / 0 | 1,0 / 0,976 | 3/15 |
| Híbrido hashing 0,65 (controle) | 0,048 (1/21) / 0,016 | 1,0 / 1,0 | 15/15 |
| Híbrido estático 0,65 | 0,095 (2/21) / 0,048 | 1,0 / 1,0 | 15/15 |
| Híbrido estático 0,35 | 0,143 (3/21) / 0,095 | 1,0 / 1,0 | 15/15 |
| Híbrido estático 0,15 | 0,286 (6/21) / 0,198 | 1,0 / 1,0 | 15/15 |
| Híbrido estático 0,05 | **0,429 (9/21) / 0,286** | **1,0 / 1,0** | 15/15 |
| Estático 0,35, `min_score=0,40` | 0,143 / 0,095 | 1,0 / 1,0 | 7/15 |
| Estático 0,35, `min_score=0,50` | 0 / 0 | 1,0 / 1,0 | 0/15 |

Leitura honesta: é o primeiro sinal semântico real no regime cego
(1/21 → 9/21), mas longe de resolvido — 12/21 paráfrases continuam fora do
top-3, e o peso lexical precisa cair a 0,05 porque, sem tokens
compartilhados, o termo lexical só premia documentos errados que compartilham
palavras com a query (o ranking semântico puro também é 9/21). Sem corte, os
falsos positivos seguem 15/15; o corte que zera negativos (0,50 no peso
0,35) também zera o regime cego, então nenhum default muda: o embedder
entra opt-in, atrás do protocolo, com diretório de modelo fornecido pelo
operador. Custos registrados: tabela derivada de professor externo
(proveniência/licença/tamanho viram dependência), ~2,4 ms/parágrafo longo
nesta máquina com cache (9,97 ms sem), carga ~1,3 s. Próximo passo natural:
queries de recall mais realistas (menos adversariais que sinônimo-forçado) e
chunking de registros longos antes de qualquer default; ou modelo estático
maior/multilíngue medido no mesmo protocolo.

## Integração opt-in no CLI/contexto (2026-12-11, passo executado)

O embedder estático medido acima deixou de ser só API Python/script de
pesquisa: `--memory-embedder-dir PATH` (com `--memory-lexical-weight` e
`--memory-min-score` opcionais, que exigem o diretório para nunca serem
ignorados em silêncio) liga o híbrido ao `--memory-search` e ao
`--use-memory-context` da tarefa, reportando `semantic_search: true` e
`retrieval: hybrid_static_embedding`. Nenhum default mudou: sem a flag o
CLI segue lexical (`semantic_search: false`), nenhum peso é baixado ou
embutido, e diretório ausente/corrompido falha com erro em vez de cair
para lexical sem avisar. Smoke com o mesmo `potion-base-8M` local:
query sem tokens compartilhados (`stale notes removed`) ranqueou o fato
de expiração acima do de fatura (semântico 0,65 vs 0,51, peso lexical
0,05) — smoke de integração, não nova medição de qualidade; os números
que valem continuam os da tabela acima. Próximo passo segue sendo
queries de recall mais realistas e chunking de registros longos antes de
qualquer default, ou modelo estático maior/multilíngue no mesmo protocolo.

## Chunking de registros longos (2026-12-11, passo executado — resultado negativo)

O chunking registrado como próximo passo foi implementado opt-in
(`embed_chunk_chars` em `aurix/memory/retrieval.py`: janelas sobrepostas de
~N caracteres, score semântico = melhor janela, teto de 64 janelas/registro,
default `None` = registro inteiro, como antes) e medido em
`run_chunking.py` / `results-chunking-2026-12-11.json`, mesmo protocolo e
mesmo modelo pinado (SHA-256 conferido). O corpus cresceu para 131
parágrafos desde a rodada estática; o controle inteiro reproduziu os
números que valem (9/21 sem tokens no peso 0,05; 21/21 com tokens;
negativas 15/15):

| Config | Sem tokens R@3/MRR | Com tokens R@3/MRR | Falsos positivos |
|---|---|---|---|
| Inteiro 0,05 (controle) | **0,429 (9/21) / 0,286** | 1,0 / 1,0 | 15/15 |
| Chunk 200, 0,05 | 0,381 (8/21) / 0,294 | 1,0 / 0,976 | 15/15 |
| Chunk 400, 0,05 | 0,381 (8/21) / 0,214 | 1,0 / 1,0 | 15/15 |
| Chunk 800, 0,05 | 0,429 (9/21) / 0,286 | 1,0 / 1,0 | 15/15 |
| Chunk 400, 0,35 | 0,143 (3/21) / 0,095 | 1,0 / 1,0 | 15/15 |

Leitura honesta: chunking **não ajudou** aqui — e este corpus mal consegue
julgá-lo, porque os parágrafos têm 98–599 caracteres (mediana 370): janela
de 800 é o registro inteiro (resultado idêntico, como esperado) e janelas
menores só fragmentam o contexto que a média de tokens usa. A hipótese de
diluição continua plausível para registros realmente longos (memórias de
milhares de caracteres), mas sem um corpus desses ela está não-testada, não
confirmada. Consequência: o parâmetro fica opt-in na biblioteca, sem flag
no CLI e sem virar default; o próximo passo que destrava é corpus de
registros longos ou queries de recall mais realistas — não mais chunking
neste corpus.

## Queries de recall realistas (2026-12-12, passo executado)

O próximo passo registrado acima foi executado (`run_realistic.py`,
`results-realistic-2026-12-12.json`): mesmo corpus (131 parágrafos), mesmas
21 âncoras, k=3, candidatos=500 e mesmo modelo estático pinado (SHA-256 no
JSON), mas cada query é uma pergunta natural de recall ("does it remember
my prompts automatically?", "can the tools read files outside the project
folder?") — nem keyword-stuffed (R@3 1,0) nem sinônimo-forçado sem tokens
(lexical 0/21, estático 9/21). Sobreposição medida: fração de tokens da
query presentes no parágrafo relevante média 0,287, mediana 0,333, mín 0,
máx 0,5. Nenhum parâmetro foi ajustado nestas queries: pesos/cortes são a
grade já registrada, então este é um conjunto held-out para eles.

| Config | R@3 | MRR | Falsos positivos |
|---|---|---|---|
| Lexical | 0,143 (3/21) | 0,111 | 15/15 |
| Híbrido hashing 0,65 (controle) | 0,286 (6/21) | 0,214 | 15/15 |
| Híbrido estático 0,65 | 0,286 (6/21) | 0,238 | 15/15 |
| Híbrido estático 0,35 | 0,429 (9/21) | 0,357 | 15/15 |
| Híbrido estático 0,15 | **0,524 (11/21)** | **0,444** | 15/15 |
| Híbrido estático 0,05 | 0,476 (10/21) | 0,429 | 15/15 |
| Estático 0,05, `min_score=0,30/0,40` | 0,476 / 0,476 | 0,429 | 15/15 |
| Estático 0,35, `min_score=0,40` | 0,429 | 0,357 | 13/15 |

Leitura honesta: no regime realista o lexical desaba (21/21 → 3/21) e o
estático é o melhor sinal disponível, mas 11/21 está longe de resolvido —
metade das perguntas naturais não traz o fato certo no top-3. O peso 0,15
vence aqui e 0,05 vencia no regime cego; escolher entre eles por estas
queries seria calibração, então nenhum default muda. Os falsos positivos
seguem 15/15 nas negativas realistas e o `min_score` continua sem separar:
corte que reduz FP (0,40 no peso 0,35: 13/15) mal move, e no peso 0,05 não
move nada. Limites: queries escritas pelo autor contra fatos conhecidos,
um relevante por query, só inglês (PT contra registros EN é o passo
multilíngue separado). Próximo passo natural: modelo estático
maior/multilíngue neste mesmo protocolo de queries realistas, ou corpus de
registros longos — medido, não presumido.

## Queries realistas em PT contra registros EN (2026-12-12, passo multilíngue)

O passo multilíngue registrado acima foi executado (`run_realistic_pt.py`,
`results-realistic-pt-2026-12-12.json`): mesmo corpus (131 parágrafos EN),
mesmas 21 âncoras, k=3, candidatos=500, mesmo modelo estático pinado
(SHA-256 conferido, idêntico ao da rodada EN) e mesma grade de
pesos/cortes já registrada — cada query é a tradução natural em português
da pergunta realista EN, escrita antes de medir e sem ajuste depois. O
controle EN foi remedido na mesma árvore e reproduziu exatamente os
números acima (lexical 3/21; estático 0,15 = 11/21). Sobreposição de
tokens PT↔EN: média 0,032, mediana 0 — só cognatos e termos técnicos
(JSON, Docker, cache).

| Config | R@3 | MRR | Falsos positivos |
|---|---|---|---|
| Lexical | 0,048 (1/21) | 0,048 | 6/15 |
| Híbrido hashing 0,65 (controle) | 0,143 (3/21) | 0,111 | 15/15 |
| Híbrido estático 0,65 | **0,238 (5/21)** | **0,167** | 15/15 |
| Híbrido estático 0,35 | **0,238 (5/21)** | 0,135 | 15/15 |
| Híbrido estático 0,15 | 0,095 (2/21) | 0,071 | 15/15 |
| Híbrido estático 0,05 | 0,095 (2/21) | 0,071 | 15/15 |
| Estático 0,35, `min_score=0,40` | 0,190 (4/21) | 0,111 | 13/15 |

Leitura honesta: o gap cross-lingual é grande — o melhor PT (5/21) é
menos da metade do melhor EN (11/21) no mesmo protocolo, e a preferência
de peso inverte: em EN o estático dominando (0,15) vence; em PT vence o
peso lexical alto (0,65), porque o modelo estático pinado é inglês e o
pouco sinal que resta são cognatos/termos técnicos casados lexicalmente.
Escolher peso por estas queries seria calibração, então nenhum default
muda. O lexical PT retorna pouco (FP 6/15 nas negativas, contra 15/15 do
híbrido): em PT ele mais se abstém por falta de casamento do que acerta.
Limites: traduções do autor, um relevante por query, só PT→EN. Próximo
passo natural: modelo estático multilíngue neste mesmo protocolo PT
(medido contra estes 5/21), ou corpus de registros longos — sem presumir
que o modelo maior resolve.

## Expansão PT→EN determinística (2026-12-12, sem baixar modelo)

Antes do modelo multilíngue, foi medido o interim de custo zero
(`run_realistic_pt_dict.py`, `results-realistic-pt-dict-2026-12-12.json`):
`pt_en_expansion=True` em `retrieve_memories` (opt-in, default desligado) —
dicionário manual de vocabulário comum PT (geral + software) e regras de
sufixo cognato (-ção→-tion, -dade→-ty, -mente→-ly, -vel→-ble) em
`aurix/memory/pt_en.py`, sem modelo, rede ou tokens. Mesmo protocolo da
rodada PT (131 parágrafos EN, 21 queries PT, k=3, candidatos=500, mesmo
modelo estático pinado, mesma grade de pesos, 5 negativas PT); os controles
sem expansão remedidos na mesma árvore reproduziram exatamente a rodada
anterior (lexical 1/21; estático 0,65 = 5/21).

| Config | R@3 | MRR | Falsos positivos |
|---|---|---|---|
| Lexical (controle) | 0,048 (1/21) | 0,048 | 6/15 |
| Lexical + PT→EN | **0,571 (12/21)** | 0,484 | 8/15 |
| Estático 0,65 (controle) | 0,238 (5/21) | 0,167 | 15/15 |
| Estático 0,65 + PT→EN | 0,667 (14/21) | 0,548 | 15/15 |
| Estático 0,35 + PT→EN | **0,714 (15/21)** | **0,579** | 15/15 |
| Estático 0,15 + PT→EN | 0,667 (14/21) | 0,556 | 15/15 |

Leitura honesta: neste conjunto a expansão fecha o gap cross-lingual e até
passa o melhor EN (11/21) — mas o dicionário foi escrito pelo autor depois
de ver as 21 queries da rodada anterior, então **não é estimativa held-out**:
fraseado PT não visto vai pontuar menos, conforme a cobertura do dicionário.
O que fica provado é o mecanismo (token PT casa via equivalente EN; query
expandida alimenta o embedder inglês). Nenhum default muda: expansão segue
opt-in até medir em queries PT novas/held-out ou comparar com modelo
estático multilíngue neste mesmo protocolo — esse continua o próximo passo.

## Queries PT held-out da expansão PT→EN (2026-12-12, passo executado)

O próximo passo registrado acima foi executado
(`run_realistic_pt_heldout.py`, `results-realistic-pt-heldout-2026-12-12.json`):
15 perguntas PT novas, ancoradas em parágrafos do mesmo corpus (131) que
**não** estavam entre os 21 casos anteriores, escritas e congeladas antes de
medir e sem reler o dicionário; regra pré-registrada de não editar o
dicionário depois do resultado e de nenhum default mudar nesta rodada.
Mesmo protocolo: k=3, candidatos=500, mesmo modelo estático pinado, mesma
grade de pesos, 5 negativas PT novas.

| Config | R@3 | MRR | Falsos positivos |
|---|---|---|---|
| Lexical (controle) | 0,267 (4/15) | 0,156 | 6/15 |
| Lexical + PT→EN | 0,400 (6/15) | 0,300 | 6/15 |
| Estático 0,65 (controle) | 0,400 (6/15) | 0,300 | 15/15 |
| Estático 0,65 + PT→EN | **0,600 (9/15)** | 0,456 | 15/15 |
| Estático 0,35 + PT→EN | 0,533 (8/15) | **0,500** | 15/15 |
| Estático 0,15 + PT→EN | 0,533 (8/15) | 0,456 | 15/15 |

Leitura honesta: o mecanismo generaliza para fraseado/tópicos não vistos —
a expansão soma +2/15 no lexical e +3/15 no estático 0,65 — mas abaixo do
conjunto visto (melhor 15/21 = 0,714 lá, 9/15 = 0,600 aqui), como esperado
sem calibração no held-out. Os controles held-out já partem mais altos que
os da rodada PT original (lexical 4/15 vs 1/21) porque estes tópicos têm
mais cognatos/termos técnicos, então a comparação válida é dentro da
rodada, não entre rodadas. Amostra pequena (15), queries do autor, um
relevante por query. Nenhum default muda: expansão segue opt-in; o próximo
passo continua sendo o modelo estático multilíngue neste protocolo (agora
com um held-out PT para comparar sem calibrar nele) ou corpus de registros
longos.

## Corte min_score no held-out PT (2026-12-12, passo executado)

Os falsos positivos do held-out PT eram 15/15 no estático; o sweep de
`min_score` (`run_realistic_pt_cutoff.py`,
`results-realistic-pt-cutoff-2026-12-12.json`) reusou os mesmos 15 casos +
5 negativas congelados, sem editar dicionário nem queries, grade fixa
0,0–0,5, expansão PT→EN ligada. Pré-registrado: nenhum default muda; varrer
neste conjunto o gasta como held-out puro para escolha de corte — um default
futuro exige queries PT novas para confirmar.

| Config | min_score | R@3 | MRR | Falsos positivos |
|---|---|---|---|---|
| Lexical + PT→EN | 0,0 | 0,400 (6/15) | 0,300 | 6/15 |
| Lexical + PT→EN | 0,2 | 0,333 (5/15) | 0,267 | 2/15 |
| Lexical + PT→EN | 0,3 | 0,200 (3/15) | 0,133 | 0/15 |
| Estático 0,65 + PT→EN | 0,0 | 0,600 (9/15) | 0,456 | 15/15 |
| Estático 0,65 + PT→EN | 0,2 | 0,600 (9/15) | 0,456 | 15/15 |
| Estático 0,65 + PT→EN | 0,3 | 0,533 (8/15) | 0,422 | 2/15 |
| Estático 0,65 + PT→EN | 0,4 | 0,133 (2/15) | 0,133 | 0/15 |

Leitura honesta: existe um joelho útil — `min_score=0,3` no estático corta
os falsos positivos de 15/15 para 2/15 perdendo só 1 hit (9→8/15), ao
contrário da rodada cega EN, onde o corte que zerava negativos também
zerava o recall. Mas é 1 conjunto pequeno (15+5) e o corte foi escolhido
nele: candidato a default opt-in documentado, não default. Próximo passo:
confirmar 0,3 em queries PT novas (held-out de verdade para o corte) ou o
modelo estático multilíngue neste protocolo.

## Confirmação do corte 0,3 em queries PT novas (2026-12-12, passo executado)

O sweep acima escolheu 0,3 no próprio conjunto held-out, gastando-o para
escolha de corte. A confirmação (`run_realistic_pt_cutoff_confirm.py`,
`results-realistic-pt-cutoff-confirm-2026-12-12.json`) congelou 15 perguntas
PT novas ancoradas em parágrafos fora dos 36 casos já usados + 5 negativas
PT novas, antes de medir, sem reler/editar o dicionário. Regra
pré-registrada: 0,3 confirmado se cortasse os falsos positivos pelo menos
pela metade vs 0,0 perdendo no máximo 1 hit. Mesmo protocolo (corpus 131,
k=3, candidatos=500, expansão PT→EN, modelo estático pinado, SHA conferido).

| Config | min_score | R@3 | MRR | Falsos positivos |
|---|---|---|---|---|
| Lexical + PT→EN | 0,0 | 0,400 (6/15) | 0,367 | 12/15 |
| Lexical + PT→EN | 0,2 | 0,400 (6/15) | 0,367 | 3/15 |
| Lexical + PT→EN | 0,3 | 0,267 (4/15) | 0,233 | 0/15 |
| Estático 0,65 + PT→EN | 0,0 | 0,467 (7/15) | 0,311 | 15/15 |
| Estático 0,65 + PT→EN | 0,2 | 0,467 (7/15) | 0,311 | 15/15 |
| Estático 0,65 + PT→EN | 0,3 | 0,467 (7/15) | 0,311 | 3/15 |
| Estático 0,65 + PT→EN | 0,4 | 0,200 (3/15) | 0,167 | 0/15 |

Leitura honesta: regra cumprida — no estático, 0,3 corta FP de 15/15 para
3/15 sem perder nenhum hit neste conjunto novo (no sweep anterior perdia
1), e 0,4 continua destruindo o recall nos dois conjuntos. Isso confirma
0,3 como candidato documentado a opt-in para busca estática+PT→EN; ainda
não é default (2 conjuntos pequenos, queries do autor, um relevante por
query). Próximo passo: documentar 0,3 como recomendação opt-in na CLI/docs
de memória, ou o modelo estático multilíngue neste protocolo.

## Opt-in exposto na CLI (2026-12-12)

`--memory-min-score` já existia para busca híbrida; agora também vale no
modo lexical (sem `--memory-embedder-dir`), sempre opt-in com default 0
(sem corte). O help da CLI documenta 0,3 como recomendação confirmada
para busca estática + PT→EN (FP 15/15 → 3/15 nas queries PT novas, sem
perder hits); no lexical o mesmo corte é mais agressivo (R@3 0,400 →
0,267 no conjunto de confirmação), então quem usa lexical deve medir no
próprio corpus. O JSON de `--memory-search` agora sempre reporta
`min_score`. Nenhum default mudou.
