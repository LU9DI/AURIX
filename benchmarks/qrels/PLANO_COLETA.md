# Plano de coleta de qrels reais (dev ≥300 / held-out ≥600)

Estado: ferramenta pronta (`coleta.py`), **zero julgamentos coletados**.
Nenhum dado é inventado; sem fonte+juiz definidos por Lucas, não há coleta.

## Aritmética (split 33/67 de `selar.py`)
- Para dev ≥300 **e** held-out ≥600 no split por hash: coletar **~910–950
  queries** anotadas (a variância do hash pede margem; selar recusa abaixo).
- Pool por query: top-10 da união dos sistemas comparados (BM25 atual,
  cross-encoder opcional, baseline lexical) — pooling clássico TREC,
  folha cega (sem sistema/rank/score; `coleta.py` recusa esses campos).
- Esforço: 950 × 10 docs × 2 anotadores = **19.000 julgamentos**;
  a ~20–30 s/julgamento = **105–160 h** de anotação humana. Pool top-5
  corta pela metade, mas enviesa contra sistemas que trazem doc novo
  (recall do pool) — decisão de Lucas, registrar no pré-registro.

## Protocolo
1. Fonte do corpus + queries reais com `consent_basis` por documento
   (fail-closed já em `consent_basis.py`); dado pessoal só com base LGPD
   nomeada. Holdouts já gastos (BEIR etc.) **não** são reutilizados como
   held-out novo.
2. `coleta.py folha pool.jsonl > folha.jsonl` — ordem embaralhada, cega.
3. Dois anotadores independentes, grau 0–3 com guia de anotação de 1 página
   (exemplos de cada grau no domínio do corpus) antes de começar.
4. `coleta.py ingerir folha_a.jsonl folha_b.jsonl` → `queries.json` só com
   consenso/adjudicado, relatório com kappa e divergências. Meta de
   qualidade: kappa ≥0,6; abaixo disso, revisar guia e reanotar amostra.
5. Divergências adjudicadas por terceiro (ou consenso dos dois com registro
   `adjudicado: true`), nunca por média.
6. Atingidos os mínimos: `selar.py queries.json > manifesto.json`, commit do
   manifesto; held-out só em avaliação pré-registrada, sem tuning nele.
   Gate de promoção inalterado: ΔnDCG@10 ≥+0,010, IC95 inferior >0 no
   held-out selado, RSS ≤0,4 GiB, recall exato — sem isso, nada vira default.

## O que falta de Lucas (decisões, não código)
- **Fonte**: qual corpus/queries reais (ex.: logs/queries de produto com
  consentimento, corpus público licenciado novo não gasto, documentos
  próprios) e a base LGPD/licença de cada documento.
- **Juiz(es)**: quem anota (Lucas + quem?), ou juiz LLM — se LLM, exige
  validação prévia contra amostra humana (kappa reportado) e registro de
  modelo/prompt; julgamento de LLM sem essa validação não sela.
- **Pool**: top-10 (padrão acima) ou top-5 aceitando o viés de pool.
- **Domínio/idioma** das queries (PT-BR presumido, confirmar) e guia de
  graus 0–3 aprovado antes da primeira folha.
