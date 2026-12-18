# Quorum fallback — shadow em consultas julgadas públicas (pré-registro)

Pré-registrado em 2026-12-18 ANTES de baixar/medir esta fatia.
Variante: `aurix.quorum_search.search_quorum` opt-in (default
inalterado), até aqui só com gate sintético
(`docs/QUORUM_FALLBACK.md`). Nada é servido nem promovido:
shadow calculado ao lado do baseline.

## Consultas julgadas públicas licenciadas

SQuAD v1.1 dev (Rajpurkar et al. 2016), licença CC BY-SA 4.0,
`consent_basis=public-license`, fonte oficial
`https://rajpurkar.github.io/SQuAD-explorer/dataset/dev-v1.1.json`,
SHA-256 esperado
`95aa6a52d5d6a735563366753ca50492a658031da74f301ac5238b03966972c9`
(registrado no #173; divergência aborta sem medir). Documento =
parágrafo; relevante = parágrafo da pergunta (1 qrel por consulta,
Recall@10 = hit rate). Dado não vendorado no repo.

Fatia: reserva `hash % 5 == 2` da regra AZTI-20
(`sha256("aurix-azti20-stopword-shadow-v1:<qid>")`), disjunta das
fatias gastas 0 (#173) e 1 (#174); fatias 3/4 seguem reserva.
Elegível: <= 20 termos únicos; acima excluída e contada.

## Protocolo e gate shadow (congelados)

Baseline = `ContentIndex.search` default, limit 10. Shadow =
`search_quorum` opt-in, limit 10, parâmetros default da variante.
Default conferido idêntico antes/depois em 100% das elegíveis.
Primária: Recall@10 nas consultas onde o quorum dispara.

Gate shadow (todos exigidos; falhar = evidência negativa
registrada, sem tuning nem re-execução nesta fatia):

1. quorum dispara em >= 80 elegíveis e falhas do baseline >= 100;
2. delta da primária (shadow − baseline, pareado nas disparadas)
   >= +0,02 absoluto;
3. IC95 do delta (bootstrap pareado, 10.000 reamostragens, seed
   20261218) com limite inferior > 0;
4. regressões nas passantes do baseline <= 0,5% das passantes;
5. consultas sem disparo idênticas ao baseline 100%;
6. default idêntico antes/depois 100%;
7. p95 shadow < 80 ms/query.

## Gate de promoção (separado, continua bloqueado)

Passar no shadow NÃO promove. Promoção a default segue exigindo
corpus real consentido de Lucas + consultas julgadas/qrels dele
(`docs/REAL_CORPUS_PROMOTION_SPEC.md`: dev >= 300, held-out
>= 600, >= 80 disparos, delta >= +0,02, IC95 > 0, regressão
<= 0,5%) + decisão explícita dele. Corpus público não é corpus
real de uso; nenhum consentimento é inventado aqui.

## Resultado (execução única, 2026-12-18)

Arquivo medido: 4.854.279 bytes, SHA-256 confere com o
pré-registrado (2.067 documentos, 10.570 perguntas). JSON:
`research/retrieval-quality/results-quorum-shadow-squad-slice2-2026-12-18.json`.
Pré-registro: commit `5f1aca3`, antes do download/medição.

| métrica | valor |
|---|---|
| amostradas fatia 2 / inelegíveis / elegíveis | 2.134 / 10 / 2.124 |
| quorum disparou | **35** (< 80 exigidos) |
| falhas baseline | 935 |
| delta Recall@10 nas disparadas | **−0,0857** (IC95 [−0,2286, +0,0571]) |
| só-shadow / só-baseline | 2 / 5 |
| regressões nas passantes | 5/1.189 (0,42%, dentro de 0,5%) |
| Recall@10 geral baseline → shadow | 0,5598 → 0,5584 |
| sem disparo idênticas / default inalterado | 2.089/2.089 / 2.124/2.124 |
| p95 shadow | 15,94 ms/query |

**Gate shadow NÃO atingido** (disparos, delta e IC95 falham):
evidência negativa registrada, sem tuning nem re-execução nesta
fatia (gasta para esta variante; fatias 3/4 seguem reserva).
Leitura honesta: em perguntas naturais SQuAD o AND vazio com
quórum n−1 é raro (35/2.124) e, quando dispara, o filtro perde
mais do que ganha vs OR relaxado (2 ganhos, 5 perdas) — o
mecanismo provado no sintético não generaliza aqui. Default
inalterado, promoção segue bloqueada (corpus real de Lucas +
qrels + decisão dele).
