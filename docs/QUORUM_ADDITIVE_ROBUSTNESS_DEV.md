# Quorum additive fill — robustez no dev gasto (pré-registro rodada 35)

Pré-registrado ANTES de medir, sobre `f6a471b` (additive fill dev
positivo: baseline 2.359, atual 2.354, aditivo 2.362 hits; 67
disparos, regressões 9→1, vitórias 4). Só fatias SQuAD 2+3 já
gastas; fatia 4 intacta (reserva). Default inalterado; promoção
segue bloqueada sem corpus real com `consent_basis` por fonte e
qrels selados (`sha256_qrels_sealed`). Nenhum corpus/qrel novo.

Pergunta: o +3 líquido é consistente ou artefato de poucas
consultas / de uma fatia só / de preencher com qualquer coisa?

## Análises e limiares congelados (TODOS exigidos)

1. **Split disjunto**: fatia 2 e fatia 3 separadas. Em cada uma:
   hits aditivo − baseline ≥ 0 E regressões aditivo ≤ regressões
   atual.
2. **Bootstrap pareado** sobre as elegíveis (10.000 reamostras,
   seed 20261219): P(delta aditivo−baseline > 0) ≥ 0,80 E
   P(delta aditivo−atual > 0) ≥ 0,99. IC95 percentil reportado;
   se cruzar 0, declarar sinal fraco mesmo passando.
3. **Controle negativo permutado**: nas consultas disparadas,
   preencher as vagas com a baseline top-10 de OUTRA consulta
   disparada (permutação determinística seed 20261219, sem
   auto-atribuição), mesma contagem de vagas. Exige: hits
   permutado − baseline ≤ 0 E hits aditivo − permutado ≥ 3.
4. **Invariantes**: consultas não disparadas com aditivo ==
   baseline exato (mesma lista) em 100%; zero duplicatas
   `(source,id)`; aditivo ⊆ quorum-top-10 ∪ baseline-top-10 em
   100% das elegíveis.
5. **Leave-one-out**: removendo qualquer consulta única, net
   aditivo−baseline ≥ +2.

Todos cumpridos = `robust_dev_signal` (sinal de dev gasto, NÃO
promove, NÃO vira default, NÃO dispensa corpus/qrels/fatia 4).
Qualquer falha = `fragile_dev_signal`, registrado com número,
sem tuning adicional e sem queimar a fatia 4.

## Resultado (dev 2+3, 4.206 elegíveis, hash SQuAD conferido)

Reproduz o rodada 34: baseline 2.359, atual 2.354, aditivo 2.362
hits, 67 disparos, regressões 9→1, vitórias 4.

- Split disjunto: fatia 2 (2.124 elegíveis, 35 disparos) net +1
  (1.190 vs 1.189), regressões 1 vs 5 do atual; fatia 3 (2.082,
  32 disparos) net +2 (1.172 vs 1.170), regressões 0 vs 4.
  Consistente nas duas, nenhuma carrega o resultado sozinha.
- Bootstrap pareado 10.000× seed 20261219: aditivo−baseline
  P(>0)=0,8756 (discordantes 4/1), IC95 net [−1, +8] — cruza 0:
  sinal fraco vs baseline, como pré-declarado. Aditivo−atual
  P(>0)=0,9996 (discordantes 8/0), IC95 [+3, +14].
- Controle negativo permutado: 2.355 hits, net −4 vs baseline;
  aditivo − permutado = 7. Preencher com baseline alheia não
  recupera as perdas de poda; o ganho é do conteúdo, não das
  vagas.
- Invariantes: 0 falhas (não disparadas idênticas ao baseline,
  zero duplicatas, nada fora de quorum ∪ baseline).
- Leave-one-out: net mínimo +2 removendo qualquer consulta.

**Veredito: `robust_dev_signal`** — todos os limiares
pré-registrados cumpridos. Leitura honesta: robusto como
correção da poda vs shadow atual (8/0 discordantes, controle
negativo limpo, consistente por fatia); fraco como ganho sobre
o baseline (+3, IC95 cruza 0). Fatia 4 intacta, default
inalterado, promoção segue bloqueada sem corpus real com
`consent_basis` e qrels selados.

JSON: `research/retrieval-quality/results-quorum-additive-robustness-dev-2026-12-19.json`
Reproduzir: `python research/retrieval-quality/run_quorum_additive_robustness.py`
