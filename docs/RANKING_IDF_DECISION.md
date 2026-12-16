# Ranking IDF: decisão, evidência e bloqueio (2026-12-15)

## Decisão vigente

**IDF não é promovido.** `ContentIndex.search` mantém
`ranking="current"` como padrão; `ranking="idf"` continua
experimento opt-in, reversível. Nenhuma mudança de padrão foi
feita nesta fatia, e CI verde não é lançamento nem aprovação de
promoção. A decisão final de ordenação é do mantenedor (Lucas),
com corpus real.

## Evidência existente (independente do método, sem ajuste)

1. Fixture autoral enviesado para termos raros
   (`tests/test_host_contract_cache_ranking.py`): current top1
   0/10, MRR 0.500; idf top1 10/10, MRR 1.000. O fixture foi
   construído de um jeito que favorece IDF por construção; ele
   justifica manter o experimento, não promover.
2. Held-out sintético rotulado (`aurix/evaluation/ranking.py`,
   360 docs, 12 tópicos, 48 consultas, qrels graduados do
   tópico/subtópico gerador — não da raridade de termos),
   reexecutado nesta fatia sem alterar método nem corpus:
   current top1 48/48, MRR 1.000, nDCG@10 0.8938; idf top1
   48/48, MRR 1.000, nDCG@10 0.8922 (0 vitórias / 2 derrotas /
   46 empates por consulta). Fora do fixture enviesado, IDF é
   neutro-a-ligeiramente-pior. Sintético não é corpus real.

## Bloqueio: corpus real legítimo indisponível nesta fatia

Comparação em corpus real held-out exige documentos reais +
consultas + julgamentos de relevância independentes (qrels) que
não tenham sido escritos por quem implementou o método.
Verificação feita no repositório (2026-12-15):

- Os únicos qrels do repo são os sintéticos de
  `aurix/evaluation/ranking.py` (busca por `qrels` em `*.py`
  fora de backup/cache).
- Os artefatos `research/slotfill/*real-corpus*` são corpus de
  código do próprio repositório para slot-filling, sem consultas
  nem julgamentos de relevância de recuperação; usá-los como
  corpus de ranking exigiria inventar qrels — evidência
  fabricada, recusada.
- Baixar um dataset externo (ex.: BEIR/MS MARCO/TREC) não foi
  autorizado nesta fatia e, pela regra do projeto, download
  exige fonte oficial, hash, formato seguro, scan e licença
  verificados antes do uso. Rotular relevância à mão pelo autor
  do método também não é evidência independente.

Portanto o bloqueio é registrado em vez de fabricar corpus ou
ajustar o método para favorecer IDF (ou o current).

## Critérios pré-registrados para uma futura promoção

Registrados agora, antes de ver qualquer corpus real, para a
medição futura não ser ajustada ao resultado. Promover IDF a
padrão exige **todos**:

1. Corpus real held-out: documentos e consultas reais,
   julgamentos de relevância independentes do implementador,
   split held-out não usado em nenhum ajuste do método.
2. nDCG@10 do idf ≥ current + 0.01 (ganho material, não ruído),
   com vitórias por consulta > derrotas.
3. MRR e top1 do idf não piores que current − 0.005.
4. Mesmo conjunto de resultados (só ordenação muda) e sem
   regressão de latência relevante na busca local.
5. Decisão explícita do mantenedor após ver a medição.

Se qualquer critério falhar, o padrão continua `current` e o
experimento segue opt-in ou é removido por decisão do
mantenedor.

## Próximo desbloqueio

Lucas fornece ou autoriza um corpus real legítimo (dataset
público com fonte oficial + checksum + licença verificada, ou
consultas reais de uso com julgamentos independentes). O loader
já existe (`aurix/evaluation/corpus_loader.py`, 2026-12-15):
manifesto JSON local fail-closed — proveniência obrigatória
(fonte nomeada, URL https sem credenciais, licença SPDX em
allowlist, data de coleta, `held_out` e `qrels_independent`
declarados `true`), SHA-256 canônico sobre entries+queries
(`corpus_digest`), qrels validados contra ids únicos, qualquer
dúvida recusa o corpus inteiro sem índice parcial.
`evaluate_real_corpus(path)` mede os dois rankings e reporta os
critérios pré-registrados 2–3, sem promover nada: o critério 5
(decisão explícita do mantenedor) e o padrão `current` ficam
intactos. Limite honesto: checksum prova integridade contra o
manifesto, não a verdade da fonte/licença/independência
declaradas — verificar isso na fonte oficial é passo do
mantenedor antes de fornecer o arquivo. Nenhum corpus real foi
carregado ainda; nenhuma evidência nova de ranking existe.

## Registro da fatia

- Alteração: este documento + fatia secundária de
  integração/cache/sanitização (cérebro offline no contrato de
  host: ask/feedback/cache_stats/invalidate_cache), sem tocar
  no ranking nem no padrão.
- Testes: ver relatório da fatia (suíte focada + completa).
- Limitações: evidência de ranking continua sintética/enviesada;
  nenhuma alegação de qualidade em corpus real.
- Hashes (SHA-256) dos artefatos de ranking ao registrar:
  - `aurix/evaluation/ranking.py`: `098d3593d099bbdbeabab60bcc320c559d3688083ef781d0bf0584cd3047efa7`
  - `aurix/content_index.py`: `6570f4aafb134f9f9632e7878e7bfa907fa6024eb284cab38d8da6e01f85545e`
  - `tests/test_ranking_evaluation.py`: `6f1bd81a7b5244e3fdb4724f9ce64bb430033a7689c2298d755114536219fa90`

## Candidato BM25 opt-in (2026-12-16)

Pesquisa dirigida ao gargalo (ordenação): a literatura de IR é
consistente em que BM25 = IDF x saturação de TF x normalização
por comprimento do documento (k1~1,2-2,0, b~0,75), e que fusão
de rankings (RRF) só ajuda quando há rankers complementares.
O `idf` atual tem só o primeiro termo (com log de TF, sem
normalização por comprimento): documento longo e repetitivo
ainda vence por repetição. Por isso `ranking="bm25"` entra como
terceiro candidato **opt-in** (k1=1,2, b=0,75 padrão, sem ajuste
ao fixture; TF ponderado por campo como indexado, título x10),
medido pelo mesmo `evaluate` no mesmo corpus sintético e, quando
existir, no mesmo corpus real do loader. **Nada é promovido**:
padrão continua `current`, e bm25 só vira padrão se passar nos
mesmos critérios pré-registrados acima (corpus real held-out,
nDCG@10 >= current + 0,01, vitórias > derrotas, MRR/top1 sem
piora, decisão explícita do mantenedor). Resultado sintético,
seja qual for, não é evidência de promoção. RRF fica registrado
como próximo candidato apenas se bm25 e current se mostrarem
complementares em corpus real -- sem corpus, fusão seria ajuste
no escuro.

## Critério 4 implementado (2026-12-16)

O critério 4 pré-registrado acima (mesmo conjunto de resultados,
só a ordenação muda; sem regressão relevante de latência) agora é
medido: `ranking.evaluate` reporta
`{candidate}_vs_current_criterion4` (paridade do multiset de ids
por consulta no limite avaliado + latência mediana por consulta
medida na mesma passagem) e `promotion_gate` exige
`same_result_set` e `latency_not_regressed`, fail-closed na
ausência da evidência. Limiar de latência registrado antes de
qualquer corpus real: mediana do candidato <=
max(1,25x mediana do current, mediana do current + 1 ms) -- a
folga absoluta evita que ruído sub-milissegundo decida o gate em
corpus pequeno; a razão limita regressão real em escala. Isso
completa o gate pré-registrado (critérios 1-4 medíveis; 5 segue
decisão explícita do mantenedor) sem promover nada: padrão
`current`, bm25/idf opt-in, nenhum corpus real carregado.

## Limiar de relevância binário (2026-12-16)

Um corpus real legítimo provavelmente chega com qrels binários
(grade máximo 1, formato BEIR/MS MARCO). Até aqui `evaluate`
media MRR/top1 só em grade 2: num corpus binário ambos liam
exatamente zero para qualquer ranking e os critérios de
não-regressão do gate passavam por vacuidade. Correção
pré-registrada antes de qualquer corpus real:
`relevance_threshold` = 2 se existir algum julgamento grade 2
(medições graduadas/sintéticas registradas não se movem), senão
1; `evaluate` reporta `top1_relevant` nesse limiar e
`promotion_gate` lê esse campo quando presente (dicts legados
sem ele mantêm `top1_grade2`). O limiar deriva só dos qrels,
nunca da saída de um ranking. Nada promovido: padrão `current`,
bm25/idf opt-in, nenhum corpus real carregado.
