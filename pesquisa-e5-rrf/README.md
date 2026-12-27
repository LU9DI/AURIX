# Aurix e5-small — RRF dev (sem lote selado)

Relato do usuário em 26/12/2026, não reverificado neste workspace/GitHub:
Quati hit@3 e5-small 44/49 vs BM25 39/49; PT→EN hit@10 15/21 vs 5/21.

Busca em 26/12/2026: `search_code` GitHub LU9DI/AURIX por `e5-small` e
`Quati` retornou 0; workspace local sem código/resultados e5, sem modelo em
cache e sem sentence-transformers/transformers/torch/onnxruntime/datasets.
Portanto RRF/Belebele reais **não rodaram**: falta autorização nomeada para
baixar modelo e datasets, ou entregar rankings JSONL já gerados.

Harness pronto e fail-closed (`rrf_dev.py`): consome rankings JSONL
`{qid,relevant,bm25,e5,absent}`, ajusta peso RRF num conjunto e valida no
outro nos dois sentidos, reporta hit@k/MRR, IC95 bootstrap pareado vs BM25,
regressão em consultas ausentes e análise de erros
(both/bm25_only/e5_only/neither, ganhos/perdas do RRF). Congela candidato só
com ganho cross-dataset nos dois sentidos e regressão absent ≤2pp.

Uso após destravar dados:
`python3 rrf_dev.py --quati quati.jsonl --belebele belebele.jsonl`
