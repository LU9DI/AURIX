# Stopword rescue — prova fora do sintético, shadow AZTI-20 (pré-registrado)

Estado do #171 verificado ao vivo em 2026-12-17: mergeado
(`feat/stopword-rescue`, opt-in, default byte-idêntico, gate apenas
sintético em docs/STOPWORD_RESCUE.md). Esta é a prova seguinte:
corpus público novo, não gasto, em modo shadow — o resgate é
calculado ao lado do baseline e nada é servido nem promovido.
Default inalterado qualquer que seja o resultado; promoção segue
exigindo corpus real consentido de Lucas + decisão dele. Nenhum
corpus real de Lucas e nenhum consentimento são inventados aqui:
`consent_basis=public-license`.

## Corpus (novo, não gasto)

SQuAD v1.1 dev (Rajpurkar et al. 2016): 10.570 perguntas naturais
sobre 2.067 parágrafos de 48 artigos da Wikipedia, licença
CC BY-SA 4.0 declarada na página oficial. Nunca usado neste
projeto (busca de código `squad` em LU9DI/AURIX: 0 resultados em
2026-12-17); NFCorpus/FiQA/ArguAna gastos intocados; SciFact
segue fora pela licença conflitante já registrada. Fonte oficial:
`https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json`
(~5 MB). O dado não é vendorizado no repo; o runner baixa (ou lê
`--path`), registra SHA-256/tamanho do arquivo e só então mede.
Documento = parágrafo (título do artigo + contexto); relevante =
parágrafo da pergunta (1 por query; Recall@10 = hit rate).

## Protocolo AZTI-20 (congelado ANTES do download/1ª execução)

- Amostra shadow de 20%: query entra se
  `int(sha256("aurix-azti20-stopword-shadow-v1:<qid>")[:8],16) % 5 == 0`
  (só depende do id, cego a resultados). Os ~80% restantes ficam
  intocados como reserva para confirmação futura pré-registrada.
- Elegível: <= 20 termos únicos (bound do módulo #171); acima
  disso é excluída e contada, nunca truncada em silêncio.
- Baseline = `ContentIndex.search` default (`current+relaxed`),
  limit 10. Shadow = `search_stopwords` opt-in, limit 10.
  Default conferido idêntico antes/depois da chamada shadow.
- Falha = baseline Recall@10 = 0; passante = baseline = 1.
- Gate (todos exigidos; falhar = evidência negativa registrada,
  sem tuning nem re-execução neste corpus):
  1. resgate dispara em >= 30 queries elegíveis (senão inconclusivo);
  2. Recall@10 shadow nas falhas > 0 (delta sobre 0 por construção);
  3. sign test pareado unilateral (só-shadow vs só-baseline) p < 0,01;
  4. **zero regressão nas passantes** (nenhuma perde o parágrafo);
  5. queries sem resgate idênticas ao baseline 100%;
  6. default idêntico antes/depois 100%.
- Reproduzir: `python research/retrieval-quality/run_stopword_shadow.py`
  (baixa o dev oficial; `--path` usa cópia local). Testes de CI
  são offline, com fixture sintética em formato SQuAD — CI não
  baixa corpus.

Limite honesto: perguntas escritas sobre o parágrafo e parágrafos
com stopwords próprias não são o cenário PT do #171 (stopword
ausente dos docs); isto mede o mecanismo em texto real público,
não qualidade no corpus de Lucas. Depois desta execução a amostra
AZTI-20 está gasta para esta variante.

## Resultado (execução única, 2026-12-17)

Arquivo medido: 4.854.279 bytes, SHA-256
`95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9`
(2.067 documentos, 10.570 perguntas — confere com o publicado).
JSON completo:
`research/retrieval-quality/results-stopword-shadow-azti20-2026-12-17.json`.

| métrica | valor |
|---|---|
| amostradas AZTI-20 / inelegíveis >20 termos / elegíveis | 2.114 / 17 / 2.097 |
| resgate disparou | 277 |
| falhas baseline (Recall@10=0) | 893 |
| Recall@10 shadow nas falhas | 0 → 0,1064 (95 recuperadas) |
| passantes baseline | 1.204 |
| regressões nas passantes | **5** (Recall@10 shadow 0,9958) |
| Recall@10 geral baseline → shadow | 0,5742 → 0,6171 |
| só-shadow / só-baseline, sign test unilateral | 95 / 5, p = 6,3e-23 |
| sem resgate idênticas / default inalterado | 1.820/1.820 / 2.097/2.097 |
| p95 shadow | 3,34 ms/query |

**Gate NÃO atingido**: 5 dos 6 critérios passam, mas o critério 4
(zero regressão nas passantes) falha com 5 perdas — quando o
resgate dispara, o AND sem stopwords exclui o parágrafo-ouro se
ele não contém algum termo de conteúdo da pergunta, mesmo com o
baseline relaxado tendo acertado. É evidência real fora do
sintético de ganho líquido forte (+95/−5) **e** de que "sem
regressão por construção" só vale onde o AND original é não-vazio
ou o resgate não dispara — não é garantia geral. Sem tuning, sem
re-execução nesta amostra (gasta para esta variante), reserva de
~80% intocada. Default inalterado, nenhuma promoção; qualquer
variante corrigida (ex.: resgate só acrescentar, nunca substituir)
exige pré-registro novo e a reserva ou corpus novo, mais decisão
de Lucas para promoção.
