# Benchmark: providers CPU-only dentro do loop do Orchestrator

Pergunta: um provider sem tokens/GPU consegue completar tarefas reais de
inspeção neste repositório dirigindo o loop de ferramentas existente?

## Método

`run.py` executa os mesmos 10 casos (`cases.json`), no mesmo workspace
(raiz deste repositório), mesmo orçamento de passos (8) e mesmos checks
determinísticos (`aurix.evaluation.benchmark`), para dois providers:

- `ngram`: completação byte n-grama (baseline CPU-only existente);
- `structured`: política determinística inspect → ast_index/search → read → resposta
  extrativa com citações (`aurix/providers/structured.py`).

```bash
python research/cpu-agent-benchmark/run.py \
  --output research/cpu-agent-benchmark/results-2026-12-11.json --repetitions 3
```

Requer numpy para o baseline n-grama (`pip install '.[cpu-lm]'`).

## Resultado (2026-12-11, 3 repetições, Python 3.12.3)

| Provider | Passou | Latência mediana/caso |
|---|---|---|
| ngram | 0/30 | 180 ms |
| structured | 30/30 | 408 ms |

Saída bruta: `results-2026-12-11.json` (suite_sha256 registrado dentro).

## Leitura honesta e ressalvas

- Os casos foram escritos junto com o provider estrutural e são perguntas
  de localização lexical ("onde X está definido") + dois casos de
  honestidade (símbolo sem definição; tarefa de mudança que ele recusa
  fingir). **Não** medem geração de código, qualidade de patch nem
  paridade com agentes de fronteira.
- O n-grama foi projetado para completação, não para seguir o protocolo
  JSON do Orchestrator; 0/30 mede esse desencontro de protocolo, não a
  qualidade de completação (medida à parte em bits por byte no README).
- Um caso se autocontaminou na primeira execução: o "símbolo inexistente"
  aparecia no próprio `cases.json` e era citado como evidência. A correção
  foi principled, não cosmética: menção ≠ definição — tarefa de definição
  exige linha `def/class` e o ranking prefere fonte a docs/testes/research.
- Latência é wall-clock de uma máquina, inclui construção do corpus do
  n-grama no primeiro caso e busca literal em todo o repositório no
  structured. O structured é mais lento por caso; o ganho é completar a
  tarefa com evidência citável, não velocidade.
- Próximo nível de evidência: tarefas com oráculo de testes (proposta que
  precisa passar na suíte) comparando structured+recuperação, modelo
  local e, futuramente, um provider HPSI atrás da mesma interface.

## Oráculo de testes (passo 3 de `research/cpu-only-agent/README.md`)

`oracle_run.py` compara providers na suíte autônoma
(`benchmarks/autonomous-smoke/suite.json`, 3 fixtures com defeito conhecido:
`add`, `clamp`, `slugify`) sob o mesmo orçamento — mesmas tarefas,
`max_steps`, timeout e isolamento, provider fresco por repetição, digest da
suíte conferido idêntico entre providers
(`aurix/evaluation/oracle_compare.py`). Um modelo local entra só com
`--ollama-model NOME`, sob o mesmo orçamento; sem isso, nada usa rede.

```bash
python research/cpu-agent-benchmark/oracle_run.py \
  --output research/cpu-agent-benchmark/oracle-results-2026-12-11.json \
  --repetitions 1
```

Resultado (2026-12-11, 1 repetição, Python 3.12.3; saída bruta em
`oracle-results-2026-12-11.json`):

| Provider | Passou | Fixes demonstrados | Status |
|---|---|---|---|
| structured | 0/3 | 0 | `no_unique_proposal` ×3 |
| ngram | 0/3 | 0 | `no_unique_proposal` ×3 |

Leitura honesta: é o zero esperado e agora medido sob o mesmo orçamento —
o structured recupera evidência mas não gera patch (termina em
`need_context`), e o n-grama não segue o protocolo. O harness é a entrega
desta fatia: quando existir geração restrita atrás do verificador (passo 4,
moldes/slots) ou um modelo local for avaliado, a comparação já é
mesmas-tarefas/mesmo-orçamento, com repetições. Fixtures pequenas e
autoraes não medem paridade com agentes de fronteira nem tarefas reais de
repositório; ampliar a suíte é trabalho futuro registrado, não alegação.

## Atualização 2026-12-11 (índice AST, passo 1)

Tarefas de definição agora consultam primeiro a ferramenta read-only
`ast_index` (símbolos/imports/calls via AST, `aurix/tools/ast_index.py`);
`required_tools` dos casos `locate-*` mudou de `search_text` para
`ast_index` (suite_sha256 novo; o resultado histórico acima não foi
reescrito). Nova medição, 1 repetição (`results-ast-2026-12-11.json`):
structured **10/10**, ngram 0/10. Custo honesto: latência mediana do
structured subiu para ~2,3 s/caso (o índice varre o repositório a cada
consulta; cache/invalidação incremental é trabalho futuro, como no PR #8).

## Atualização 2026-12-12 (listagem por sufixo no ast_index)

O cache de parse em processo (chave caminho+mtime+tamanho) já existia; o
custo warm restante era a listagem: `index_workspace_python` listava até
1000 entradas de qualquer tipo e filtrava `.py` depois — além do custo,
num workspace com mais de 1000 entradas não-Python antes dos `.py`, o
índice era truncado silenciosamente (regressão coberta por teste com 1005
`.txt` antes do módulo-alvo). `list_files` ganhou `suffix=` opcional: o
filtro roda antes dos checks resolve/stat por entrada e o limite conta só
arquivos que casam; regras de ignorados/sensíveis/symlink inalteradas.

Medição nesta máquina, A/B intercalado (15 repetições, mediana), neste
repositório (445 entradas, 134 módulos Python): listagem antiga 198,1 ms
→ por sufixo 86,7 ms (−56%); consulta warm do índice (cache 134/134 hits)
mediana 87,4 ms. Nova rodada do benchmark (1 repetição,
`results-ast-suffix-2026-12-12.json`): structured **10/10**, mediana
1.240 ms/caso; ngram 0/10. Ressalva: a mediana histórica de ~2,3 s/caso
foi outra máquina/carga e anterior ao cache de parse, então a comparação
controlada é o A/B de listagem, não o antes/depois do benchmark. O custo
warm restante é a travessia do workspace a cada consulta; cache de
travessia com invalidação segue trabalho futuro.

## Atualização 2026-12-12 (travessia sem `relative_to`/`resolve` por entrada)

O custo warm restante registrado acima era a travessia a cada consulta.
Perfil da listagem por sufixo neste repositório: `Path.relative_to`
(recomputado por entrada, inclusive na poda de diretórios) e
`Path.resolve()` por arquivo casado dominavam. A travessia agora carrega
o caminho relativo e os vereditos ignorado/sensível descendo a árvore
(`_iter_workspace_entries` em `aurix/tools/workspace.py`): diretórios
ignorados/sensíveis/symlink continuam podados e nunca listados, arquivos
symlink continuam recusados, e sem symlink no caminho o `resolve()` por
entrada era redundante. Equivalência conferida contra a implementação
anterior neste repositório (listagem completa, por sufixo, com limite e
de subdiretórios: saídas idênticas) e por teste novo de política
(symlink de arquivo/diretório, `.env`, `.GIT`, listagem de subdiretório).

Medição A/B intercalada nesta máquina (21 repetições, mediana, listagem
`.py` deste repositório, 136 arquivos): antiga 59,1 ms → nova 7,7 ms
(−87%); consulta warm do índice (cache 136/136 hits) mediana 19,4 ms.
Nova rodada do benchmark (1 repetição,
`results-ast-traversal-2026-12-12.json`): structured **10/10**, mediana
1.602 ms/caso; ngram 0/10. Ressalva: a mediana do benchmark subiu vs.
os 1.240 ms da rodada anterior sob carga paralela de outras tarefas na
mesma máquina — a comparação controlada é o A/B de listagem, não o
antes/depois do benchmark; o restante da latência por caso é busca
literal e leitura, não a travessia.
