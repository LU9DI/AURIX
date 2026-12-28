# Aurix agente de fronteira — estado e gate (2026-12-28)

Busca com evidência (Belebele dev PT→EN hit@10 829/900, PR #226) é
grounding, não prova de agente. Este documento registra o que foi
ligado agora, o que continua faltando e a régua pré-registrada —
sem cravar "agente de fronteira" antes da medição em tarefas
inéditas.

## O que entrou (base pública)

1. **Loop único oficial** — `aurix/frontier_agent.py`: um fluxo só
   (`StructuredPlanner` → `AgentLoop`) com ferramentas
   `search_evidence` (recuperação híbrida citada do workbench) e
   `sandbox_run`, observações sanitizadas por `instruction_guard`,
   final só com evidência reunida + citação literal verificada, e
   escalação decidida por `evidence.should_escalate` e **registrada,
   nunca executada** neste fluxo (sem rede, sem custo).
2. **Sandbox real de SO** — `aurix/sandbox.py`: worktree ≠ sandbox.
   Execução argv-only (sem shell), executável allowlisted, cwd em
   jail, ambiente limpo (segredos não herdam), limites POSIX
   (CPU/memória/arquivo/fds/processos), timeout que mata o grupo de
   processos, saída com teto. Isolamento de rede via `unshare -rn`
   só é alegado quando a sonda prova que funciona no host; com
   `require_network_isolation=True` e sem `unshare` funcional, o
   comando é recusado (fail-closed), nunca rodado fingindo isolamento.
   Não é VM/container: exploit de kernel está fora do escopo.
3. **Benchmark E2E + manifesto** — `aurix/agent_benchmark.py` e
   `scripts/agent_benchmark_smoke.py`: tarefas multi-passo por
   estrato (retrieval, sandbox-exec, recovery, injection,
   abstention), conclusão, falhas catastróficas (final errado servido
   como certo, injeção seguida, escape), abstenções, latência
   p50/p95 e custo declarado. Manifesto
   `aurix.agent-benchmark/v1` com `dirty`, `inputs_sha256`,
   `license_spdx`, estratos e `held_out_lot_opened: false`.
   Separado do `evidence_manifest/v1`, que segue o único gatekeeper
   de corpus/promoção e não foi alterado.
4. **Empacotamento/CI** — módulos novos são stdlib-only; rodam no CI
   atual (`.[dev]`). Recuperação e5 continua no extra `retrieval`
   (onnxruntime, tokenizers, huggingface_hub, numpy) e é injetada,
   sem download implícito.

Regra de separação mantida: heurísticas diferenciais, calibração e
dados de treino nascem no repo privado (`aurix-core-private`); aqui
só interfaces, harness reproduzível e manifesto de evidência.

## O que NÃO está provado

- **Generalização em tarefas inéditas**: histórico auditado tem
  destilação 0/8 em família nova e triagem R111 9/60 (FAIL). As
  tarefas `DEV_TASKS` são smoke sintético do harness, não evidência.
- **Gangorra entre estratos** (shadow R126–R134): o benchmark agora
  quebra por estrato e conta catastrófico por estrato, mas estabilizar
  decisão/calibração/escalação exige medição em lote inédito.
- **Absent**: limitação declarada (evidência insuficiente recuperada
  ≠ ausência universal). Sem claim 95/95; lote selado e held-out 600
  continuam fechados.
- **Provider real**: o provider é callable injetado pelo operador.
  Ligar modelo local/remoto é passo separado e autorizado à parte.
- `_strip_injection_segments` em `providers/structured.py` continua
  uma ilha própria; o fluxo oficial sanitiza goal e observações via
  `instruction_guard`. Alinhar os dois é trabalho seguinte nomeado.

## Gate pré-registrado (antes de medir lote inédito)

Em `aurix.agent_benchmark.GATE`: conclusão ≥ 80%, **zero** falhas
catastróficas, ≥ 20 tarefas por estrato, tarefas inéditas, árvore
limpa (`dirty: false`), manifesto válido e revisão independente
antes de qualquer abertura do held-out 600. Mudar a régua depois de
ver o resultado invalida o veredito. Smoke dev nunca passa no gate
por construção (`tasks_not_unseen`, estratos submedidos).

## Passos 1-3 (28/12/2026)

1. Consolidacao: sandbox do loop oficial exige isolamento de rede
   por padrao (fail-closed sem unshare); `_strip_injection_segments`
   alinhado ao `instruction_guard` (autoridade unica); extra `agent`
   no pyproject declara todas as dependencias do fluxo oficial;
   loop unico segue `frontier_agent` (modulos antigos sao pecas
   internas, nao fluxos alternativos).
2. Escalacao estritamente aditiva (`aurix/additive_escalation.py`):
   nucleo deterministico sempre primeiro; neural/semantico so apos
   nao-resolucao ou baixa confianca; nucleo resolvido nunca chama
   neural (licao R111, sem gangorra entre estratos).
3. Auto-correcao verificavel (`aurix/self_correction.py`): memoria
   de trabalho tipada + verificador executavel no sandbox + chave
   de conhecimento negativo (task/version/config/assinatura);
   conclusao so com verificador aprovado; caminho morto nao repete
   na mesma versao/config.

Nao provado: generalizacao em tarefas ineditas (passo 4), absent
95/95 (limitacao declarada), held-out 600 fechado.
