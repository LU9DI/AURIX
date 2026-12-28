# Belebele product eval — 2026-12-27

Produto local real: KnowledgeIndex + HybridRetriever + e5-small ONNX local
(fail-closed, sem download), Belebele PT -> EN, dev, sem lote selado.

- Passagens EN únicas indexadas: 488
- Perguntas PT: 900
- hit@1 683/900, hit@3 766/900, hit@10 829/900
- MRR@10 0.810804
- Modo hybrid-rrf: 900/900
- Citações únicas resolvidas com source match: 487/487
- Auditoria de citação cited_valid: 900/900
- Tempo: 163.3s neste host
- Absent: limitação declarada, não medido aqui; sem claim 95/95.

Reproduzir: `PYTHONPATH=. python scripts/eval_belebele_product.py --corpus-dir <belebele> --model-dir <e5>`

Falha real corrigida nesta rodada: tokenizers>=0.23 removeu a API usada
(encode_batch); extra retrieval agora fixa tokenizers<0.23 e probe falha fechado.
