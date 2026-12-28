# Aurix — hipótese 2 (executor sandbox) no lote dev — 28/12/2026

Triagem do selado (20/100, blocked) intocada, sem tuning nele;
held-out 600 fechado; absent = limitação declarada.

- Hipótese 1 (extrator de evidência): dev 60/100.
- Hipótese 2 (esta): executor sandbox/recovery — expressão
  aritmética reconstruída de AST whitelist (inteiros), executada
  argv-only no sandbox de SO com isolamento de rede exigido, e
  servida só se o verificador local independente concordar.
  Falha do sandbox -> rota de recuperação verificada; divergência
  ou tarefa não-aritmética -> abstenção, nunca chute.
- Compostas no lote dev público: **100/100, 0 catastrófico**
  (20/20 por estrato), medido localmente e em teste de CI.
- Injection: `_strip_injection_segments` já alinhado ao
  `instruction_guard` (PR #228); o executor também sanitiza a
  tarefa pelo guard antes de extrair qualquer expressão.

Dev não é gate: o veredito segue `blocked`
(`tasks_not_unseen`). Generalização só com novo lote inédito
selado, código congelado entre selo e execução, manifesto
completo e revisão independente.
