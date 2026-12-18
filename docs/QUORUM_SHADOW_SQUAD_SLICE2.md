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
