# Workbench: e5 local + UI/API mínima

Busca híbrida BM25 + `intfloat/multilingual-e5-small` (ONNX CPU, mesma
receita medida em `pesquisa-e5-rrf/`: prefixos `query:`/`passage:`,
mean pooling, normalização L2) fundida pelo RRF congelado
(same-lang `w_e5=0,8`, cross-lang e5 puro, `k=60`).

## Fail-closed honesto

Nada é baixado, nunca. O e5 só entra se o modelo já estiver em disco
(`--e5-model-dir`, `$AURIX_E5_MODEL_DIR`,
`.aurix/models/multilingual-e5-small` ou `pesquisa-e5-rrf/model`, nos
layouts `onnx/model_O4.onnx`+`onnx/tokenizer.json` ou arquivos planos)
e o extra opcional estiver instalado (`pip install -e ".[retrieval]"`).

- Sem modelo/deps: a busca é **BM25-only rotulada** — banner na UI,
  campo `semantic` com os motivos em toda resposta e em `/api/health`.
- Com `--require-e5`: o servidor **recusa subir** (exit 2) sem e5 local.
- A varredura semântica é limitada a 5.000 trechos (cache por
  `citation_id`); truncamento aparece em `semantic.scan_truncated`.
- Evidência continua `pendente`; absent segue limitação declarada,
  sem promessa 95/95.

## Uso

```bash
aurix --index-add ./docs            # indexa no KnowledgeIndex local
aurix --workbench                   # http://127.0.0.1:8765
aurix --workbench --require-e5 --workbench-corpus-lang pt
```

API somente-leitura: `GET /` (UI), `GET /api/health`,
`GET /api/search?q=...&limit=5`, `POST /api/search {"query": "..."}`.
Bind padrão `127.0.0.1`; exponha além disso só atrás de autenticação.
