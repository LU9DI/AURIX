# Aurix e5-small — RRF dev (sem lote selado)

Resultados reais dev executados em 27/12/2026 (e5-small ONNX O4, BM25 local):
Quati pool julgado hit@3 BM25 39/49, e5 42/49, RRF w=0,8 **45/49**;
Belebele PT→EN hit@10 BM25 304/900, e5 **829/900**, RRF w=0,8 824/900.
Config dev congelada: same-lang RRF w_e5=0,8 k=60; cross-lang e5 puro
(roteador idioma 99,86% dev). Ressalva: Quati usa pool de documentos
julgados pelos qrels (reranking no pool, não recuperação livre no corpus
de 1M). `freeze_candidate=false` no artefato remoto: ganho pontual sem
IC95 inferior positivo nos dois sentidos não congela candidato.
Absent FAIL: precisão máxima ~76,7% (gate 95/90); sem lote selado
autorizado enquanto abstenção não passar.

## Proveniência dos resultados
Artefato canônico nesta pasta: `resultados.json`
SHA-256 `1b6e2e3dad41a027263492582b18b0a15e8ccd736827d282ac36d0a3a9262b43`
(cópia íntegra da execução dev de 27/12/2026; hash conferido na cópia).
Configuração: e5-small ONNX O4 (prefixos query/passage), BM25 local,
candidato dev w_e5=0,8 k=60. Datasets/protocolo: Quati 1M qrels pool
julgado hit@3 (49 presentes); Belebele PT pergunta → 488 passagens EN
hit@10 (900). Código: branch `pesquisa/e5-rrf-dev-20261226`, base local
`16f42d0a572c32e40d8e228fbe8e696f4fd48963` + correções locais não
publicadas. `freeze_decision` rejeita freeze se hash divergir ou este
relatório não estiver vinculado ao hash (`verify_provenance`).
Estados absent explícitos: `PASS`/`FAIL`/`NOT_EVALUATED`/`ERROR`;
`NOT_EVALUATED` nunca autoriza freeze.

Harness fail-closed (`rrf_dev.py`): consome rankings JSONL
`{qid,relevant,bm25,e5,absent}`, ajusta peso RRF num conjunto e valida no
outro nos dois sentidos, reporta hit@k/MRR, IC95 bootstrap pareado vs BM25,
regressão em consultas ausentes e análise de erros. Congela candidato só
com ganho cross-dataset nos dois sentidos, **IC95 inferior > 0** e absent
**medido** com regressão ≤2pp (absent `None` não congela).

Uso: `python3 rrf_dev.py --quati quati.jsonl --belebele belebele.jsonl`

## Candidato dev w_e5=0,8 k=60 + abstenção/roteamento
Cross-lingual (`qlang != corpus_lang` ou `cross_lingual=true`) usa w_e5=0,8,
k=60; mesmo idioma base 0,5. Confiança = scores explícitos `e5_scores`/
`bm25_scores` ponderados (normalizados pelos presentes) ou, sem scores,
top fused normalizado. Abaixo de tau: ranking vazio (abstenção absent).
Tau é ajustado só no conjunto de tune (midpoints, objetivo hit-absent_return)
e validado no outro, nos dois sentidos. Sem lote selado.

Gate GPT integrado (absent primeiro, roteamento depois): PASS abstenção
precisão ≥95%, detecção absent ≥90%, zero fabricada crítica (doc em
`critical` retornado em query absent); só então roteamento ≥95% de acurácia
cross-lingual e perda ≤2pp vs w0,8 não roteado. Medido dev: FAIL_ABSENT
(precisão máx ~76,7%), roteamento não julgado pelo absent-first.

## Seletor de abstenção por concordância (27/12/2026, dev sem lote selado)
`absent_concordancia.py`: sinais independentes do score E5 (concordância
BM25×E5, margem RRF, estabilidade do reranking, evidência lexical Belebele,
calibração por percentil, regra fail-closed), absent = relevante removido dos
rankings, ajuste num conjunto e validação no outro. Veredito FAIL_ABSENT:
cross-dataset AUC 0,59–0,61 e oráculo precisão@detecção95 ≈0,51–0,53;
in-domain Belebele AUC 0,62–0,65 (0,69–0,71 com lexical), muito abaixo do
gate 95/95/≤5. Hipótese "sinais internos bastam" abandonada; próximo:
evidência negativa/cobertura do corpus. Detalhe
`resultados-absent-concordancia.json`.

## Auditoria de cobertura / evidência negativa (27/12/2026, dev sem lote selado)
`absent_cobertura.py`: facetas da query (conteúdo, entidades, números/datas,
raros por DF) auditadas nos textos top-k e no corpus inteiro (Quati: varredura
do quati_1M.tsv, 1.000.000 docs, pool 1896/1896 textos; Belebele: 488
passagens EN, query PT, match prefixo4/exato). Absent = relevante fora dos
rankings E do corpus auditado (DF/co-ocorrência sem ele). Nenhuma feature usa
score/rank/concordância. Veredito FAIL_ABSENT: cross oráculo P@D95
50,0%/51,1% (AUC 0,56/0,61), metades Belebele 58,8%/58,2% (AUC 0,74),
diagnóstico cobertura+rank 52,1%/53,7% — muito abaixo do gate 95/95/≤5.
Linha absent com sinais internos/cobertura lexical MORTA (score E5,
cross-encoder, concordância e cobertura). Próximo fora de absent: congelar
config de recuperação (RRF w0,8) e medir em lote inédito; absent só voltaria
com verificação semântica/geração com citação obrigatória (fora do escopo).
Detalhe `resultados-absent-cobertura.json`.
