# Stopword rescue aditivo (slots limitados) — shadow AZTI-20, fatia reserva (pré-registrado)

Estado verificado ao vivo em 2026-12-17: #171 (resgate opt-in) e
#173 (prova shadow SQuAD dev, fatia AZTI-20 `hash % 5 == 0`)
mergeados na main (`3a6f223`); CI do #173 verde 4/4. Resultado do
#173: falhas baseline 893, Recall@10 shadow nas falhas
0 → 0,1064 (+95), mas **5 regressões** nas 1.204 passantes —
gate de zero-regressão NÃO atingido, nenhuma promoção, default
inalterado. NFCorpus/FiQA/ArguAna gastos intocados; nenhum corpus
real de Lucas nem consentimento inventado
(`consent_basis=public-license`, SQuAD v1.1 dev CC BY-SA 4.0).

## Causa das 5 regressões (mecanismo, sem reabrir a amostra gasta)

O resgate do #171 **substitui** o baseline relaxado (OR) pelo AND
sem stopwords quando o AND original esvazia. Se o parágrafo-ouro
não contém algum termo de conteúdo da pergunta (a pergunta usa
palavra que o parágrafo não tem), ele está fora do AND limpo por
construção — mesmo quando o OR relaxado o tinha no top-10. No
sintético do #171 o ouro tinha todos os termos de conteúdo, por
isso "sem regressão por construção" só valia lá. Nenhuma query da
fatia gasta foi reinspecionada para desenhar a variante abaixo;
a fatia `hash % 5 == 0` segue gasta e intocada.

## Variante (opt-in, default inalterado, sem promoção)

`aurix.stopword_additive.search_stopwords_additive`: quando o
resgate dispararia (AND original vazio, há stopword removível,
AND limpo não-vazio), o resgate **acrescenta sem substituir**: de
cada `limit` slots, no máximo `floor(limit * 3 / 10)` (3 em 10)
vão para os melhores hits do AND limpo que ainda não estão no
baseline, intercalados B,B,R; os demais slots preservam o
baseline relaxado na ordem original (top-7 garantido em limit=10,
antes de dedupe liberar slots mais profundos; slots vazios do baseline
podem ser preenchidos além do orçamento, pois não deslocam
ninguém). O baseline é o
default promovido e o resgate é opt-in não provado, por isso o
resgate fica com a minoria dos slots — suplemento, não troca.
Fora dessa condição, retorna o baseline idêntico anotado.
Limitado: termos distintos <= 20, limit 1..100 (limit < 4 não tem
slot de resgate e devolve o baseline). Isto NÃO garante zero
regressão por construção (ouro baseline nos ranks 8–10 pode sair);
zero regressão é critério medido do gate abaixo, não promessa.

## Protocolo AZTI-20 fatia reserva (congelado ANTES da 1ª execução nela)

- Corpus: mesmo arquivo oficial SQuAD v1.1 dev do #173
  (`https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json`,
  SHA-256 esperado
  `95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9`;
  divergência de hash aborta a leitura do resultado).
- Amostra: fatia reserva disjunta da gasta —
  `int(sha256("aurix-azti20-stopword-shadow-v1:<qid>")[:8],16) % 5 == 1`
  (~20% das perguntas, cega a resultados). As fatias 2/3/4 (~60%)
  seguem intocadas como reserva.
- Elegível: <= 20 termos únicos; acima excluída e contada.
- Baseline = `ContentIndex.search` default, limit 10.
  Shadow = `search_stopwords_additive` opt-in, limit 10, calculado
  ao lado; nada servido nem promovido. Default conferido idêntico
  antes/depois.
- Falha = baseline Recall@10 = 0; passante = baseline = 1.
- Gate (todos exigidos; falhar = evidência negativa registrada,
  sem tuning nem re-execução nesta fatia):
  1. resgate aditivo dispara em >= 30 queries elegíveis;
  2. Recall@10 shadow nas falhas > 0;
  3. sign test pareado unilateral p < 0,01;
  4. **zero regressão nas passantes**;
  5. queries sem resgate idênticas ao baseline 100%;
  6. default idêntico antes/depois 100%.
- Reproduzir: `python research/retrieval-quality/run_stopword_additive_shadow.py`
  (baixa o dev oficial; `--path` usa cópia local). Testes de CI
  offline, fixture sintética em formato SQuAD; CI não baixa corpus.

Limite honesto: mesmo limite do #173 (perguntas sobre o parágrafo,
EN, não é o cenário PT do #171 nem o corpus de Lucas). Passar no
gate aqui NÃO promove nada: promoção exige corpus real consentido
+ decisão de Lucas. Depois da execução, a fatia 1 está gasta para
esta variante.

## Resultado (execução única, 2026-12-17)

Arquivo medido: 4.854.279 bytes, SHA-256 confere com o
pré-registrado (2.067 documentos, 10.570 perguntas). JSON
completo:
`research/retrieval-quality/results-stopword-additive-azti20-2026-12-17.json`.

| métrica | valor |
|---|---|
| amostradas fatia 1 / inelegíveis >20 termos / elegíveis | 2.120 / 11 / 2.109 |
| resgate aditivo disparou (adição fora do baseline) | 112 |
| falhas baseline (Recall@10=0) | 848 |
| Recall@10 shadow nas falhas | 0 → 0,1050 (89 recuperadas) |
| passantes baseline | 1.261 |
| regressões nas passantes | **0** (Recall@10 shadow 1,0) |
| Recall@10 geral baseline → shadow | 0,5979 → 0,6401 |
| só-shadow / só-baseline, sign test unilateral | 89 / 0, p = 1,6e-27 |
| sem resgate idênticas / default inalterado | 1.997/1.997 / 2.109/2.109 |
| p95 shadow | 2,71 ms/query |

**Gate ATINGIDO** nos 6 critérios nesta fatia reserva: a variante
aditiva recuperou nas falhas praticamente o mesmo que a
substituição recuperou na fatia gasta (0,1050 vs 0,1064, fatias
distintas — comparação descritiva, não pareada) sem nenhuma das
regressões que reprovaram o #173. Isto é prova shadow fora do
sintético, não promoção: default inalterado, opt-in apenas;
promoção segue exigindo corpus real consentido de Lucas +
decisão dele. Fatia 1 gasta para esta variante; fatias 2/3/4
(~60%) intocadas.
