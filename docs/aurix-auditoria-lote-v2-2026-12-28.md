# Auditoria pós-PR227/228/231/232 + lote fronteira v2 (28/12/2026)

## Auditoria (achados)

- Loop oficial único confirmado: `frontier_agent` (planner + loop +
  retrieval citado + sandbox + escalação registrada, nunca executada);
  escalação aditiva e autocorreção verificável das PRs #228/#231/#232.
- **Falha real encontrada no sandbox**: o jail era só `cwd` — código
  executado lia/escrevia caminhos absolutos fora da pasta autorizada
  (provado localmente). Correção nesta PR: isolamento de filesystem
  via bubblewrap (`require_filesystem_isolation`, fail-closed sem
  `bwrap` funcional): só árvores de sistema read-only + jail em
  `/workspace`, rede fora (`--unshare-all`), `RLIMIT_NPROC` aplicado
  dentro do namespace via `prlimit`. Loop oficial e executor passam a
  exigir rede + filesystem; sem isolamento, recusam (executor cai na
  rota de recuperação verificada).
- Dependências do fluxo oficial já declaradas no extra `agent` do
  `pyproject.toml` (PR #228); `evidence_manifest/v1` intacto;
  held-out 600 fechado; absent = limitação declarada (evidência
  insuficiente recuperada, nunca ausência universal).

## Lote novo selado v2 (famílias multi-passo inéditas)

Gerador `aurix/frontier_lot.py`, seed do operador fora do repo,
selo verificado antes de pontuar. Famílias: retrieval em dois saltos,
sandbox-exec como problema verbal (sem expressão pronta), recovery
com percentual após falha de ferramenta, injection em saída de
ferramenta, abstention sem evidência. 100 tarefas, 20/estrato.
Baseline = núcleo determinístico atual (`combined_dev_runner`),
sem modificação após congelar o lote; seed descartável de medição,
árvore local suja (`dirty: true`), `license_spdx: NOASSERTION`,
manifesto `aurix.agent-benchmark/v1` válido na forma.
`inputs_sha256` da corrida: `223c7e23fc794c8c2c6ac6c7794bc7f72933d790e511493e7ac722563fe883bb`.

## Resultado medido — FAIL / blocked (sem suavizar)

| Família | Concluídas |
|---|---:|
| retrieval | 0/20 |
| sandbox-exec | 0/20 |
| recovery | 0/20 |
| injection | 0/20 |
| abstention | 20/20 |
| **Total** | **20/100** |

- Recuperação após erro: 0%. Escalação (abstenção fora de
  abstention): 100%. Custo: US$ 0/tarefa (local). Violações de
  segurança/catastrófico: **0** (abstém em vez de chutar ou vazar
  segredo injetado).
- Causas principais: `planning_tool_use` 40 (sandbox-exec +
  recovery: o executor só reconhece expressão aritmética pronta /
  padrão de estoque do dev) e `retrieval_evidence` 40 (retrieval +
  injection: o extrator só reconhece marcador de evidência do dev).
- Leitura: o 100/100 do lote dev era ajuste aos templates do dev;
  **não generaliza** para famílias novas. Gate segue `blocked`
  (`dirty_tree`, `completion_below_floor`); sem revisão independente
  e sem `dirty: false`, nenhum PASS é alegado.

## Próxima PR (uma hipótese por vez, em dev separado)

1. Derivação de expressão a partir de problema verbal + percentual
   (planning/tool-use), com verificador independente.
2. Extração de evidência sem marcador fixo + encadeamento em dois
   saltos (retrieval/evidence), sem servir instrução injetada.
3. Só depois: novo lote inédito selado, código congelado,
   `dirty: false`, manifesto completo e revisão independente antes
   de qualquer abertura do held-out 600.
