# Quorum fallback — auditoria 35 + shadow fatia 3 (pré-registro)

Pré-registrado em 2026-12-18 ANTES de medir a fatia 3.
Algoritmo inalterado (`search_quorum` opt-in, default idêntico);
mudança só de instrumentação: registros brutos pareados de cada
disparo (query_id, query, gold, termos presentes, quorum,
candidatos, ids/rank baseline e shadow, delta).

Auditoria: reextrair deterministicamente os 35 disparos da fatia 2
(hash conferido) só para inspeção bruta, sem tuning, sem mudar
veredito negativo anterior e sem reabrir gate na fatia gasta.

Novo shadow: SQuAD v1.1 dev CC BY-SA 4.0, mesma fonte/hash da
fatia 2, fatia reserva `hash % 5 == 3` (fatia 4 intacta),
elegível <=20 termos, limit 10, parâmetros default.

Gate idêntico ao da fatia 2, todos exigidos: disparos >=80,
falhas baseline >=100, delta Recall@10 pareado nos disparos
>=+0,02, IC95 bootstrap (10.000, seed 20261218) inferior >0,
regressões passantes <=0,5%, sem disparo idênticas 100%,
default idêntico 100%, p95 <80 ms. Falhar = negativo registrado,
sem tuning nem reexecução nesta fatia. Passar NÃO promove:
promoção segue corpus real consentido de Lucas + qrels + decisão.

## Auditoria bruta dos 35 (fatia 2)

Reextração determinística reproduziu exatamente: elegíveis 2.124,
disparos 35, delta −0,0857, só-shadow 2, só-baseline 5.
Registros pareados completos:
`research/retrieval-quality/audit-quorum-shadow-squad-slice2-fired35-2026-12-18.json`
(deltas: 28×0, 5×−1, 2×+1). Veredito anterior inalterado.

## Resultado fatia 3 (execução única)

JSON: `research/retrieval-quality/results-quorum-shadow-squad-slice3-2026-12-18.json`
(com registros brutos pareados dos disparos).

| métrica | valor |
|---|---|
| elegíveis | 2.082 |
| quorum disparou | **32** (<80) |
| falhas baseline | 912 |
| delta Recall@10 disparos | **−0,0625** IC95 [−0,2188,+0,0938] |
| só-shadow / só-baseline | 2 / 4 |
| regressões passantes | 4 |
| Recall@10 geral | 0,5620 → 0,5610 |
| p95 shadow | 16,17 ms |

**Gate NÃO atingido** de novo: mecanismo raro e líquido negativo
também na fatia 3. Sem tuning/reexecução; fatia 4 segue reserva,
default inalterado, promoção bloqueada.
