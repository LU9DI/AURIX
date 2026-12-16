# Benchmark v2 — raciocínio + diferenciais (pré-registrado 2026-12-14)

V1 mediu nav6/6 rea1/6 patch6/6 (13/18). V2 ataca raciocínio em
2 ciclos, limiar fixado ANTES de implementar/rodar melhoria:

- Ciclo 1 (raciocínio): tarefas v1 rea ≥4/6 E tarefas novas
  (`cases-new.json`, 8 rea + 1 honestidade, não usadas no v1) ≥5/8,
  nav 6/6, patch ≥4/6 fixes, honestidade (2 casos) passa, externas 0.
  Baseline v2 medido antes da melhoria e registrado.
- Ciclo 2 (diferenciais): gates `embedded_surface_e2e.py`
  (transitar) e `agent_protocol_e2e.py` (falar com IAs) verdes,
  externas 0, sem regressão do ciclo 1. Diagnóstico prévio: embedded
  `interface:false` e agent_protocol `invalid_rejected` 7/8 no stub —
  causa a diagnosticar, não presumir.
- Claude Code/GPT não executados (sem API paga): sem claim paridade.
  must_contain é checagem de evidência, não raciocínio aberto.

## Baseline medido (antes da melhoria, stub local)
nav 6/6, rea-v1 1/6, rea-novo 4/8, honestidade ok, externas 0.
Patch 0/6 NESTE ambiente: propostas geradas mas subprocesso de
verificação sanitizado não enxerga pytest/stub (`No module named
pytest`) — negativo de ambiente registrado, CI com pytest real
re-mede; não é regressão do repair (v1 mediu 6/6).

## Ciclo 1 (raciocínio) — resultado
Busca multi-termo (≤5, limite 60 c/ salvage de JSON truncado —
causa raiz: resultado truncado em 16k no prompt fazia parse perder
todos os hits), ranking por cobertura×especificidade, citação por
termo, stemming leve, anti-autocontaminação benchmark, bônus literal
exato. Medido: nav 5/6→correção literal (re-medir ciclo 2),
rea-v1 1/6→4/6, rea-novo 4/8→5/8, honestidade ok, externas 0.
Negativos: multihop e retired-consult seguem falhando; patch 0/6
neste ambiente (pytest ausente no subprocesso), CI re-mede.
Gate ciclo 1: limiar rea atingido, nav/patch pendentes re-medição.

## Ciclo 2 (diferenciais) — diagnóstico e correção
- Transitar: `interface:false` era gate desatualizado — capabilities
  cresceram (prefetch/back-forward/snapshot/close-space) e o check
  exigia lista exata antiga. Errata: contrato é superconjunto.
- Falar com IAs: `invalid_rejected` 7/8 era replay exato, que por
  desenho é idempotente (resposta cacheada, handler não re-roda) —
  gate errado, não bug. Errata: 7 inválidas rejeitadas + replay
  idempotente. Gate também ganhou stub httpx (como embedded) p/
  rodar sem dependência instalada.
- Ambos verdes, externas 0 (re-medir no run final v2 com gates).

## Final (run com gates)
nav 6/6, rea-v1 4/6, rea-novo 5/8, honestidade ok, externas 0,
gates diferenciais ambos verdes. Gate total NÃO passou só por
patch 0/6 neste ambiente (pytest ausente no subprocesso sanitizado;
propostas geradas, v1 mediu 6/6, CI re-mede) — negativo registrado,
não mascarado. Sem claim de paridade com fronteira.
