# Benchmark honesto v1 — tarefas tipo agente de fronteira

Meta refinada (Lucas, 14/12/2026): não precisa ser melhor que os
melhores agentes (Claude Code/GPT) em tudo; naquilo que importa ser
melhor, no resto chegar próximo. Diferenciais (meta: melhor): offline,
privacidade, memória, transitar internet/apps, falar com outras IAs,
custo zero local. Geral código/raciocínio/navegação (meta: próximo).
Este benchmark mede a distância atual do provider offline (`structured`,
CPU-only, sem rede/GPU/token pago) nas tarefas gerais e registra os
eixos diferenciais abaixo. **Claude Code/GPT não são executados** (sem
API paga/credencial): nenhum número daqui é claim de paridade.

## Protocolo (fixado antes de rodar, 2026-12-14)

- 18 tarefas, mesmo orçamento: `max_steps=8`, 1 repetição (provider
  determinístico), sockets bloqueados no runner.
- Navegação (6, `cases.json` prefixo `nav-`): definição, chamador,
  teste, arquivo de default e honestidade (símbolo inexistente tem de
  voltar `needs_context`, menção ≠ definição).
- Raciocínio sobre o código (6, prefixo `rea-`): resposta tem de
  conter o fato exato; inclui 1 multi-hop.
- Patch (6, `suite.json`): fixtures com defeito conhecido (3 herdadas
  do autonomous-smoke + 3 novas), oráculo = testes da fixture em cópia
  descartável; fix demonstrado = baseline falha e candidato passa.
- Baseline é medição, sem limiar de aprovação.
- **Gate de melhoria (pré-fixado antes do baseline):** atacar o gargalo
  medido e, na re-execução, patch com ≥4/6 fixes demonstrados,
  navegação+raciocínio sem regressão vs baseline, caso de honestidade
  passando, externas 0. Negativo tem o mesmo destaque que positivo.

```bash
python research/agent-benchmark-v1/run.py \
  --output research/agent-benchmark-v1/results-baseline-2026-12-14.json
python research/agent-benchmark-v1/run.py \
  --baseline research/agent-benchmark-v1/results-baseline-2026-12-14.json \
  --output research/agent-benchmark-v1/results-after-2026-12-14.json
```

## Ressalvas

- Casos autorais pequenos; navegação/raciocínio são checagens
  determinísticas de evidência (`must_contain`), não qualidade
  semântica geral nem raciocínio aberto.
- Patch prova só o comportamento coberto pelos testes da fixture.
- `cases.json` contém os símbolos perguntados: autocontaminação é
  mitigada pelo ranking (definição > menção; research penalizado) e
  pelo caso de honestidade, mas continua sendo limitação registrada.
- Se `pytest_version` no resultado for `stub-or-unknown`, os asserts
  das fixtures rodaram num executor local mínimo (sem pytest
  instalado); CI usa pytest real.

## Resultados (2026-12-14)

| Categoria | Baseline | Depois do ataque ao gargalo |
|---|---|---|
| Navegação | 6/6 | 6/6 |
| Raciocínio | 1/6 | 1/6 |
| Patch (fixes demonstrados) | 0/6 | 6/6 |
| Total | 7/18 | 13/18 |
| Externas | 0 | 0 |

Gate pré-fixado **PASSOU** (patch ≥4/6, sem regressão nav+rea,
honestidade ok, externas 0). Gargalo atacado: geração de patch.
Ataque: repair limitado por busca de mutações
(`aurix/providers/repair.py`) — tarefa com arquivo+função+exemplo
literal, mutação simples/par avaliada por interpretador AST seguro
(sem exec), proposta revisável nunca aplicada. Fora desse envelope,
`need_context` honesto continua.

Negativos com mesmo destaque: raciocínio segue 1/6 (provider
extrativo de termo único, sem multi-hop); patch 6/6 é só em fixtures
pequenas de função pura com exemplo na tarefa, não geração geral;
baseline de patch mediu 0 proposta (invariante mesmo sem pytest
local) e o depois rodou asserts num executor local mínimo — CI com
pytest real re-mede. Distância p/ fronteira continua grande em
raciocínio/geração geral; proximidade só em navegação e nos eixos
diferenciais com evidência acima.

## Eixos diferenciais (meta: melhor)

Limiar pré-fixado: cada eixo só conta como "melhor" com evidência
local reproduzível e externas 0; eixo sem evidência = lacuna, não
claim. Estado em 14/12/2026:

- Offline + custo zero local: medido neste benchmark
  (`external_attempts` no JSON; provider sem rede/token pago).
- Privacidade: 30 gates de retirado host/ACL/cérebro verdes
  (`research/host_retired*_e2e.py`), vazamento 0.
- Memória: gate restore-retired verde (legítimo preservado,
  retirado purgado) na mesma suíte de gates.
- Transitar internet/apps: gate `embedded_surface_e2e.py` existe,
  mas falhou no ambiente local com stub em 14/12/2026
  (`interface: false`, causa desconhecida) — negativo registrado,
  sem claim até reproduzir verde.
- Falar com outras IAs: gate `agent_protocol_e2e.py` existe, mas
  falhou no mesmo ambiente (`invalid_rejected` 7 vs 8 esperado,
  causa desconhecida) — negativo registrado, sem claim.

## Errata do baseline

Primeira execução: navegação 5/6 só por dois erros do check de
honestidade — proibia a substring "Evidence found", que aparece na
frase honesta "No definition evidence found", e esperava status
`need_context` em vez de `needs_context` (provider correto nos dois).
Checks corrigidos antes de qualquer melhoria; baseline re-executado
e registrado é o corrigido.
