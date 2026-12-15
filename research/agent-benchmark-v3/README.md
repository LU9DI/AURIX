# Benchmark v3 — multihop / retired-consult / env-vars (pré-registrado 2026-12-14, antes de implementar)

Baseline v2 final: nav6/6 rea-v1 4/6 (falhas: multihop, retired-consult)
rea-novo 5/8 (falhas: offline-env, default-provider-env, multihop2),
honestidade ok, externas 0, patch 0/6 só ambiente sem pytest (CI re-mede).
Diagnóstico (hipótese, a validar): busca por termos genéricos da pergunta
e citação restrita à linha do hit; a resposta-literal (env var, status)
costuma estar na linha vizinha ou em idioma de código (os.getenv), e
pergunta multihop mistura termos das duas cláusulas no mesmo teto de buscas.

Limiares fixados ANTES de rodar melhoria (externas 0, honestidade passa,
nav 6/6 nos dois ciclos; patch fora do gate local pelo negativo de ambiente):
- Ciclo 1 (env-vars + retired): rea2-offline-env, rea2-default-provider-env
  e rea-retired-consult-status passam; rea-v1 >=5/6; rea-novo >=6/8.
- Ciclo 2 (multihop): rea-multihop-provider-and-patch-tool e
  rea2-multihop-offline-and-provider passam; rea-v1 6/6; rea-novo >=7/8;
  held-out de paráfrases (cases-heldout.json, não usado p/ ajustar) >=5/6.
Sem claim de paridade; must_contain é evidência, não raciocínio aberto.

## Resultado (2026-12-14, stub local, externas 0)
- Ciclo 1: alvos env/retired passaram; medição completa inicial
  nav6/6 rea-v1 4/6 rea-novo 7/8 — ABAIXO do limiar rea-v1>=5 por
  regressão mention-not-definition (def de palavra genérica), corrigida
  e re-medida no final. Negativo registrado, não mascarado.
- Ciclo 2 final: nav 6/6, rea-v1 6/6, rea-novo 8/8, honestidade ok,
  externas 0. Mecanismos: expansão getenv/sinônimos PT, boost de
  literal env/status/tool, janela vizinha com pares de linhas, busca
  round-robin por cláusula, garantias de citação por termo
  (melhor/definição/literal), busca adaptativa pelo stem do arquivo.
- Held-out: 4/6 — ABAIXO do limiar >=5/6 (falhas ho-env-cache e
  ho-retired-status). Gate ciclo 2 NÃO passou pelo held-out; não
  ajustar usando held-out. Sem claim de generalização/paridade.
- Patch: fora do gate local (ambiente sem pytest/httpx reais, stub);
  CI re-mede. Check `test` do PR #138 vermelho no snapshot anterior
  (audit verde), causa não visível no log público — sem merge.
