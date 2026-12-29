# Aurix — ataque aos fracos DBpedia/Arguana sem enfraquecer HotpotQA (2026-12-25/26)

**Veredito: PASS em todos os critérios pré-registrados, e os três alvos de
ataque também atingidos.** No lote selado 700, avaliado uma única vez com a
variante congelada só em calibração dev: Recall@10 any-target
**526/700 (75,1%)**, contra 472/700 do rerank anterior (+54) e 451/700 do
baseline BM25 9M (+75). Por conjunto, sem nenhum enfraquecer:

| conjunto | n | baseline 9M | RRF igual | rerank anterior | **novo (C)** | Δ vs rerank ant. | Δ vs baseline |
|---|---:|---:|---:|---:|---:|---:|---:|
| hotpotqa | 300 | 241 (80,3%) | 262 | 265 (88,3%) | **278 (92,7%)** | **+13** | +37 |
| dbpedia-entity | 200 | 134 (67,0%) | 126 | 130 (65,0%) | **144 (72,0%)** | **+14** | +10 |
| arguana | 200 | 76 (38,0%) | 57 | 77 (38,5%) | **104 (52,0%)** | **+27** | +28 |
| **pooled** | **700** | **451 (64,4%)** | **445** | **472 (67,4%)** | **526 (75,1%)** | **+54** | **+75** |

Recall@30: 581/700 (83,0%) contra 516 do rerank anterior e 513 do baseline
(hotpotqa 291/300, dbpedia 167/200, arguana 123/200). MRR@10: hotpotqa
0,711 (antes 0,672), dbpedia 0,410 (antes 0,339), arguana 0,249 (antes
0,232). Transições pareadas @10 vs rerank anterior: hotpotqa +17/−4,
dbpedia +18/−4, arguana +32/−5 — ganho largo, perda pequena, nos três.

Critérios do `PREREG.md` (gravado antes de medir qualquer coisa desta
rodada): pooled >472 **SIM** (526); nenhum conjunto cai >2,0 pp vs rerank
anterior **SIM** (todos sobem; pisos eram 259/126/73). Alvos de ataque:
dbpedia ≥134 **SIM** (144, recuperou os −4 e passou +10 do baseline);
arguana ≥82 **SIM** (104, 38,5%→52,0%); hotpotqa ≥265 **SIM** (278).
Gate formal do Aurix segue FAIL e held-out 600 trancado — isto é BM25+
rerank em inglês sobre corpus público de 12,97M docs, não gate nem
capacidade em português. CPU local, custo zero, sem download novo, sem
deletar/mover nada, sem deploy; corpus e rodada anterior somente leitura.

## Como foi selecionado (sem tocar o test)

- **Calibração só dev BEIR já em disco**: hotpotqa dev 300 queries (hash
  determinístico de 5.447) + dbpedia-entity dev todas as 67. IDs do lote
  selado lidos só para exclusão (nenhuma query dev colidiu). SHA-256 dos
  zips no `manifest.json` (licenças da rodada anterior: hotpotqa CC BY-SA
  4.0, dbpedia CC BY-SA 3.0, arguana CC BY-SA 4.0).
- **Arguana não tem split train/dev** — nada foi aprendido nela. O
  comportamento para consulta longa é extrapolação declarada do gating por
  comprimento: buckets por tokens de conteúdo (curto ≤6: 108 queries de
  calibração; médio 7–16: 219; longo >16: 40). No selado, arguana é 100%
  bucket longo (mediana 111 tokens), dbpedia 179/200 curto, hotpotqa
  242/300 médio.
- **Triagem rápida primeiro**: 60 queries de calibração (30+30) em 193,4 s
  de recuperação (incl. partida fria), extrapolação muito abaixo do teto de
  60 min; acerto da triagem não alterou fórmula/grade/limiar. Calibração
  completa: 367 queries, recuperação das 307 restantes em 728,7 s
  (3 workers; mediana BM25 principal hotpotqa 6,54 s/query, dbpedia 1,47 s;
  curtos 0,63 s e 0,12 s — CPU compartilhada, comparável entre camadas).
- Variantes fechadas no PREREG, seleção por CV 5-fold agrupada por query
  (w e λ escolhidos dentro do fold de treino; λ por CV interna 4-fold),
  guarda de não cair >2,0 pp por conjunto vs referência A:

| variante | calibração CV pooled @10 | hotpotqa | dbpedia | leitura |
|---|---:|---:|---:|---|
| A referência (RRF igual + rerank top-50 atual) | 314/367 | 260/300 | 54/67 | — |
| B fusão ponderada/gating (sem rerank) | 308/367 | 255/300 | 53/67 | **negativo: abaixo de A** |
| D rerank aprendido, pool top-50 fundido | 321/367 | 265/300 | 56/67 | positivo, mas pool limita |
| **C rerank aprendido, união top-100+100** | **330/367** | **275/300** | **55/67** | **vencedora, guarda ok** |

- **Gating aprendido**: w_curtos curto=1,0, médio=1,0, longo=**0,0** —
  idêntico nos 5 folds. Ou seja: para consulta curta/média o peso igual
  estava certo e o problema era o rerank fraco; para consulta longa a
  camada de curtos deve sair da fusão (teto pré-registrado era ≤0,25, a
  calibração escolheu 0). No selado, a fusão B sozinha fez 464/700
  (arguana 76 vs 57 do RRF igual; hotpotqa 262 e dbpedia 126 inalterados) —
  resgata arguana do desastre da fusão, mas sozinha continua abaixo dos
  472: **fusão ponderada sem rerank melhorado é FAIL**, registrado.
- **Rerank aprendido C**: regressão logística L2 (λ=0,1 escolhido em CV,
  idêntico nos folds), 19 features fixas (ranks/RRF das duas camadas,
  cossenos char/palavra texto inteiro e só título, cobertura de tokens no
  título/texto, frase exata, comprimentos, interações com comprimento da
  consulta e camada de curtos; identidade do conjunto e fonte do doc fora).
  Coeficientes padronizados maiores: cobertura de tokens no texto +0,247,
  cos_char texto +0,235, rank principal +0,173, RRF igual +0,161,
  título×consulta-curta +0,152, cos_char título +0,141; negativos:
  log comprimento consulta −0,191, camada de curtos −0,105,
  curtos×consulta-longa −0,102, rank curtos −0,088. O modelo aprendeu
  exatamente o mecanismo diagnosticado: título/cobertura para entidade
  curta, desconfiança de curto em consulta longa, e pool maior (união 200
  vs top-50: C 330 > D 321 em CV) para resgatar relevante fora do top-50.
- Critério de liberação do test cumprido em calibração (C 330 > A 314,
  guarda ok), modelo refitado em toda a calibração e congelado em
  `frozen-model.json` **antes** da avaliação final. Referência A recomputada
  no script final reproduziu 472/700 e 265/130/77 exatamente — a comparação
  pareada é válida e o selo confere
  (`11746db9…814eb`).

## Negativos e limites (mesmo destaque)

- **DBpedia em calibração quase não ganhou** (55 vs 54 de A; D fez 56):
  dev dbpedia tem só 67 queries, então a seleção ali é ruidosa. O ganho
  final +14 é real neste lote, mas a evidência de calibração para dbpedia
  era fraca — não tratar 144 como estimativa precisa do efeito.
- **Arguana segue o fraco absoluto**: 104/200 (52,0%). A recuperação ainda
  trunca a consulta de ~111 tokens para 16 termos OR — teto de candidato
  não atacado nesta rodada (mudar recuperação exigiria calibração longa que
  arguana não oferece; próximo pré-registro pode usar hotpotqa train/dev
  longo ou consultas longas sintéticas licenciadas, nunca o test).
- **Latência do rerank piorou**: avaliação final 597,8 s/700 queries
  single-thread (≈0,85 s/query, união de até 200 candidatos com char 3–5),
  contra 86,0 s do rerank top-50 anterior — ~7× mais caro, ainda menor que
  a recuperação BM25 principal (mediana 6,5 s hotpotqa), mas estudante
  destilado/otimização de features é o próximo passo de engenharia antes
  de virar pipeline padrão. Nenhum claim de latência de produção.
- Incidente: a primeira execução da avaliação final foi interrompida por
  restart do runtime aos ~5,5 min, **sem escrever resultado algum** (log
  vazio, nenhum métrica vista); o mesmo script congelado, sem alteração,
  foi reexecutado e completou — uma única avaliação final concluída, sem
  seleção a partir dela.
- O lote selado 700 agora foi usado para avaliar esta variante: qualquer
  ajuste futuro **não** pode selecionar nele. Próxima validação honesta
  exige lote fresco selado novo ou dev/train não usado.

## Próximo legítimo (exige pré-registro novo)

1. Congelar C como candidato a pipeline padrão e replicar em lote fresco
   selado novo (mesma receita, queries nunca usadas em seleção).
2. Destilar/otimizar o rerank (estudante com qrels dev/train) para cortar
   os 0,85 s/query sem perder os +54; critério de não-regressão por
   conjunto como aqui.
3. Atacar o teto de recuperação de consulta longa (seleção de termos além
   dos 16, chunking) com calibração longa fora do test — arguana 52% é o
   gargalo restante.

## Artefatos

`workspace/aurix-ataque-fracos/`: `PREREG.md` (antes de medir), `REPORT.md`,
`manifest.json` (hashes/tamanhos), `calib_retrieve.py`, `features.py`,
`calib_select.py`, `final_eval.py` (reproduzíveis, somente leitura no
corpus), `calib-candidates.jsonl` (367 dev), `calib-features.json`,
`calib-results.json`, `frozen-model.json` (pesos/w/λ congelados),
`final-results.json`, `per-query-final.jsonl`, logs.
