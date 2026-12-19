# Quorum — diagnóstico #196/#197 + uma alavanca no dev fixo

Dev fixo = fatias SQuAD 2+3 já gastas (#196/#197), só diagnóstico/
tuning. Fatia 4 intacta (reserva, não medida). Default inalterado,
nada promovido.

## Diagnóstico: poda, não ordenação

67 disparos (35+32): 4 vitórias, 9 perdas, 54 empates.
Das 9 perdas, **8 são poda** (candidatos quorum ≤10, todos exibidos
e o gold fora — filtro descartou o doc) e 1 é ordenação-ou-poda
(25 candidatos). Contagens das perdas: 1,1,1,1,1,1,2,7,25.
O shadow substitui o baseline inteiro mesmo com 1 candidato.

## Uma alavanca: margem de poda n-1 → max(2, n-2)

Ranking intocado. Dev fixo, 4.206 elegíveis, hash SQuAD conferido:

| braço | Recall@10 | hits | vitórias | regressões |
|---|---|---|---|---|
| baseline | 0,5609 | 2.359 | — | — |
| atual n-1 (67 disparos) | 0,5597 | 2.354 | 4 | 9 |
| relaxado n-2 (388 disparos) | 0,5590 | 2.351 | 49 | 57 |

**Negativo:** relaxar a margem piora (−8 hits vs baseline);
explosão de candidatos troca poda por ruído de ordenação.
Sem tuning adicional nesta rodada, fatia 4 não queimada.
Próxima alavanca candidata (experimento separado, pré-registrado):
preenchimento aditivo com baseline após candidatos quorum.

JSON: `research/retrieval-quality/results-quorum-diagnosis-dev-2026-12-18.json`

## LGPD / qrels selados — bloqueios de promoção

SQuAD aqui é `consent_basis=public-license` (CC BY-SA 4.0), só dev.
Promoção segue bloqueada (`docs/REAL_CORPUS_PROMOTION_SPEC.md`):
sem corpus real de Lucas com manifesto `consent_basis` por fonte
(owner/explicit-consent/public-license/contract), sem qrels
selados (`sha256_qrels_sealed` ausente) e sem decisão dele.
Nenhum dado real coletado ou inventado neste diagnóstico.
