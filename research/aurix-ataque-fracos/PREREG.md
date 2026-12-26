# Aurix — ataque aos fracos DBpedia/Arguana sem enfraquecer HotpotQA (pré-registro)

Data: 2026-12-25 21:42 America/Sao_Paulo. Gravado ANTES de qualquer medição
desta rodada (nenhuma query de calibração foi recuperada/pontuada ainda).
CPU local, custo zero, sem download novo, sem deletar/mover nada, sem deploy.
Corpus combinado somente leitura: 12.968.217 docs únicos
(9.037.155 camada principal + 3.931.062 curtos 50–199 chars), de
`workspace/aurix-curtos-pipeline-9m/` + `workspace/aurix-corpus-maximo-ingestao/`.

## Contexto congelado (rodada anterior, não remediar para selecionar)

- Baseline BM25 só 9M, lote fresco selado 700 (hotpotqa 300, dbpedia-entity
  200, arguana 200): Recall@10 any-target 451/700; hotpotqa 241/300,
  dbpedia 134/200, arguana 76/200.
- Fundido RRF peso igual (k=60, top-100/camada): 445/700 FAIL
  (hotpotqa 262, dbpedia 126, arguana 57).
- Rerank char/palavra TF-IDF sobre top-50 do fundido: **472/700 PASS**
  (hotpotqa **265/300**, dbpedia **130/200** = −4 vs baseline,
  arguana **77/200 = 38,5%**). Recall@30 516/700.
- Mecanismo do negativo registrado: curtos distratores diluem arguana
  (relevantes longos; curtos sozinhos 1/200) e dbpedia (entidade; título
  importa e o cosseno sobre texto inteiro dilui); hotpotqa ganha porque o
  relevante curto era o teto de cobertura.
- Gate formal do Aurix segue FAIL, held-out 600 trancado. Esta rodada não é
  gate, não é capacidade em português e não afrouxa limiar algum.

## Regra de ouro desta rodada (anti-vazamento)

- Seleção de peso, gating, hiperparâmetro e variante: **só calibração BEIR
  fora do test** — hotpotqa `qrels/dev.tsv` e dbpedia-entity `qrels/dev.tsv`
  dos zips já em disco (`workspace/aurix-corpus-maximo/raw/beir/`, licenças
  registradas na rodada anterior: hotpotqa CC BY-SA 4.0, dbpedia-entity
  CC BY-SA 3.0, arguana CC BY-SA 4.0; SHA-256 dos zips gravado no manifest
  antes de pontuar). Nenhum download novo.
- **Arguana não tem split train/dev no zip** (só test). Portanto nada é
  aprendido em arguana: o comportamento para consulta longa é extrapolação
  declarada do gating por comprimento/tipo aprendido em hotpotqa+dbpedia
  dev, com teto mecânico pré-registrado abaixo. Isso é limitação a declarar
  no relatório, não a esconder.
- O lote selado 700 (test) é usado **uma única vez, só avaliação final** da
  variante já congelada pela calibração, reusando as listas top-100/camada
  já gravadas em `aurix-curtos-pipeline-9m/per-query.jsonl` (sem nova
  recuperação BM25 no test). Se nenhuma variante passar no critério de
  calibração abaixo, o test **não é rodado** e o veredito é FAIL em
  calibração (preserva o selado).
- IDs do lote selado são lidos só para exclusão da calibração (nenhum rótulo
  do test entra em treino/seleção).

## Calibração (amostra fixa, determinística)

- hotpotqa dev: 300 queries por hash SHA-256(query_id) crescente.
- dbpedia-entity dev: todas, se ≤150; senão 150 pelo mesmo hash.
- Excluir qualquer query_id presente no lote selado 700.
- Recuperação idêntica à rodada anterior: termos únicos sem stopwords EN
  (mesma lista), máx. 16 termos, OR, `bm25(fts)`, top-100 por camada
  (principal e curtos), same-id removido se aplicável. Relevante =
  alias-mapeado (principal ∪ curtos), grade > 0.
- **Triagem rápida primeiro**: 60 queries de calibração (30 hotpotqa +
  30 dbpedia, primeiras pelo hash) só para tempo/memória/sanidade do
  pipeline e extrapolação. Acerto da triagem NÃO altera fórmula, grade ou
  limiar. Candidatos da triagem são reusados na calibração completa.
  Se o tempo extrapolado da calibração completa passar de 60 min de parede
  em CPU local, reduzir a amostra de hotpotqa dev para 200 (regra declarada
  aqui, antes de medir) e registrar.

## Variantes pré-registradas (conjunto fechado; nada fora disto é testado)

Referência A (não selecionável, só comparação em calibração): fórmula atual
— RRF peso igual + rerank top-50 `0,7·(0,6·cos_char + 0,4·cos_palavra) +
0,3·(1−(rank−1)/50)`.

B) **Fusão ponderada/gating por comprimento da consulta** (sem rerank):
   score = 1/(60+rank_principal) + w(bucket)/(60+rank_curtos), buckets por
   nº de tokens de conteúdo da consulta: curto ≤6, médio 7–16, longo >16.
   w ∈ {0; 0,1; 0,25; 0,5; 0,75; 1,0} por bucket, escolhido em calibração
   (métrica abaixo). Bucket com <30 queries de calibração: w = w do bucket
   vizinho mais próximo × 0,5. **Teto mecânico: bucket longo w ≤ 0,25**
   (extrapolação arguana declarada; relevante longo, curto é distrator).
   Empate de score: doc_id crescente.

C) **Rerank aprendido sobre a união top-100+top-100** (até 200 candidatos):
   regressão logística L2 (numpy/scipy locais, sem download), features
   fixas por candidato:
   1. RRF peso igual; 2. RRF ponderado com w(bucket) de B;
   3. 1/(60+rank_principal) (0 se ausente); 4. 1/(60+rank_curtos) (0 se ausente);
   5. está na camada de curtos (0/1); 6. cos_char 3–5 texto inteiro;
   7. cos_palavra texto inteiro; 8. cos_palavra só título;
   9. cos_char só título; 10. cobertura de tokens da consulta no título;
   11. frase exata normalizada da consulta no título (0/1);
   12. frase exata no texto (0/1); 13. cobertura de tokens no texto inteiro;
   14. log(1+len texto); 15. log(1+len título);
   16. log(1+nº tokens consulta); 17. cobertura_título × [consulta curta ≤6];
   18. está_nos_curtos × log(1+nº tokens consulta);
   19. cos_palavra × log(1+nº tokens consulta).
   Cossenos TF-IDF com IDF só sobre os candidatos da query (como antes, sem
   rótulo). **Identidade do conjunto/dataset e fonte do doc NÃO são
   features.** Rótulo: relevante alias-mapeado grade>0; peso da amostra =
   min(grade,2); peso da classe positiva = sqrt(neg/pos) da calibração.
   Features padronizadas por média/desvio da calibração. λ L2 ∈ {0,1; 1; 10}
   (objetivo médio por amostra). Empate de score: doc_id crescente.

D) Igual a C, mas candidatos restritos ao top-50 da fusão ponderada B
   (ablação de pool; protege contra diluição da união).

## Seleção em calibração (único lugar onde se escolhe)

- Validação cruzada 5-fold agrupada por query, estratificada por conjunto,
  folds por hash determinístico. w(bucket) de B e λ de C/D são escolhidos
  **dentro** de cada fold de treino quando avaliados fora dele (sem vazamento
  de fold); a escolha final refita em toda a calibração.
- Métrica de seleção: Recall@10 any-target pooled de calibração (CV).
  Guarda: nenhum conjunto de calibração cai >2,0 pp vs referência A (CV).
  Entre variantes B/C/D que respeitam a guarda, vence a de maior pooled CV;
  empate → variante mais simples (B < D < C). Empate de w/λ → menor w /
  maior λ (mais regularizado/conservador).
- **Critério para liberar o test (uma vez)**: variante vencedora com pooled
  CV estritamente maior que A e guarda respeitada. Senão: FAIL em
  calibração, test não rodado, negativos reportados com o mesmo destaque.

## Avaliação final no selado 700 (uma vez, variante congelada)

Métricas: Recall@10 e @30 any-target, MRR@10, por conjunto e pooled;
transições pareadas vs rerank 472; latência do rerank (textos buscados por
rowid nas camadas, somente leitura). Referência A e fusão B também são
computadas no mesmo script de avaliação final só para leitura pareada —
nenhuma seleção é feita a partir delas.

**PASS final somente se TODOS:**
1. Pooled Recall@10 **> 472/700** (≥473).
2. Nenhum conjunto cai >2,0 pp vs rerank atual: hotpotqa ≥259/300
   (265−6), dbpedia ≥126/200 (130−4), arguana ≥73/200 (77−4).
FAIL caso contrário, com o critério que falhou nomeado, sem redefinir depois.

Alvos de ataque (reportados à parte, não são o PASS): dbpedia ≥134/200
(recuperar os −4 vs baseline), arguana ≥82/200, hotpotqa ≥265/300
(não enfraquecer). Atingir PASS sem alvo, ou alvo sem PASS, é dito como é.

## Emendas e artefatos

Emenda só por inviabilidade técnica, declarada no REPORT com motivo antes de
pontuar o que ela afeta; senão o afetado é marcado exploratório. Artefatos em
`workspace/aurix-ataque-fracos/`: este PREREG, scripts reproduzíveis,
candidatos de calibração, modelo congelado (pesos/features/w), resultados
JSON, REPORT.md pt-BR com números e negativos, manifest com hashes.
Nada deletado/movido; corpus e rodada anterior somente leitura.
