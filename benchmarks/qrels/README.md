# Qrels seladas — manifesto dev/held-out

Sem qrels reais coletadas ainda: nenhum manifesto selado é fabricado aqui.
Quando houver queries reais anotadas (dev ≥300, held-out ≥600):

```bash
python3 benchmarks/qrels/selar.py queries.json > benchmarks/qrels/manifesto.json
```

O manifesto trava `dev_sha256` e `heldout_sha256` **separados**, com
`dev_n`/`heldout_n`. Split determinístico por hash(query_id), lados
disjuntos; `verify()` quebra com adulteração, troca de lado ou query
duplicada entre lados. Held-out só em avaliação pré-registrada, sem
tuning nele. Gate de promoção: delta nDCG@10 ≥+0,010, IC95 inferior >0
no held-out selado, RSS ≤0,4 GiB, recall exato preservado.

`consent_basis.py`: documento sem consent_basis LGPD completo não entra
(fail-closed, rejeição sempre com motivo).
