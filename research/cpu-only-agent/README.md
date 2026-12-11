# AURIX sem tokens/GPU: inventário de ideias, avaliação e norte

> **Data:** 2026-12-11 · **Norte do usuário:** o AURIX é um agente diferente,
> sem utilizar tokens e GPU, e precisamos achar uma forma de ele ser tão bom
> quanto os melhores. **Regra deste documento:** distinguir sempre ideia,
> arquitetura, protótipo e capacidade comprovada. Nada aqui promete paridade
> com agentes de fronteira sem medição comparável.

## Visão consolidada (contexto, sem unificação prematura)

Mapa conceitual do usuário: **HPSI = dados, Zion = rede, AEGIS =
privacidade, AURIX = inteligência**. Princípios comuns: verificação em vez
de confiança cega, integridade/proveniência, independência entre execução
e validação, resistência a falhas. A semelhança conceitual **não** vira
arquitetura unificada: cada projeto comprova as próprias hipóteses, com
testes e critérios específicos. Para o AURIX, o desafio declarado é
independência da verificação e confiabilidade em tarefas reais.

## Inventário de ideias minerado do GitHub (2026-12-11)

Issues abertas: nenhuma. Ideias vivem em PRs draft/abertas e documentos:

| Fonte | Ideia | Nível | Viabilidade sem tokens/GPU |
|---|---|---|---|
| PR #19 (draft) | Inteligência Estrutural Acumulativa: memória verificável, curiosidade, experimentação, composição de habilidades reutilizáveis; protocolo AURIX-IGE-01 (aquisição/transferência/composição) | ideia + arquitetura + protocolo | Alta como norte; exige executar o protocolo antes de qualquer alegação |
| PR #8 (draft) | REA-Simbólica: analisador Python AST, grafo de módulos, invalidação incremental, ferramenta read-only no Orchestrator | protótipo com testes, não mergeado | Alta: estrutura determinística é exatamente o substituto de "entendimento" por modelo |
| PR #10 (draft, empilhada) | Híbrido n-grama + GRU neural (interpolação de probabilidades) | protocolo/harness | Média: treino CPU pequeno; ganho sobre n-grama puro não demonstrado |
| PR #11 (draft, empilhada) | Slot-filling cronológico: reuso de moldes de linha e recall top-k de valores do histórico | harness de medição | Média: recall lexical ≠ correção semântica (ressalva do próprio PR) |
| PR #12 (draft, empilhada) | Regras fiscais como dados declarativos (triagem quantitativa) | harness de medição | Indireta: reduz superfície que exige geração |
| PR #14/#15 | Difusão mascarada vs. autorregressivo (Stage A/B-lite medido: AR vence em qualidade nesta escala) | protótipo medido | Baixa nesta escala; resultado honesto já registrado |
| PR #5 (draft) | Endurecimento transacional/auditoria de patches | protótipo | Alta para confiabilidade, não para capacidade |
| `research/coverage-study/` (main) | Camada determinística cobre 0,3%–8% das linhas em commits normais; identificadores conhecidos ~66–88% | medição | Limite superior honesto: estrutura sozinha não gera a decisão |
| `aurix/providers/ngram.py` (main) | Completação byte n-grama CPU-only (1,71 bpb medido) | capacidade comprovada (completação) | Não segue instruções; não dirige o loop do agente |
| `docs/reverse-engineering/` (main) | REA, acesso web limitado, autonomia com evidências | arquitetura + partes implementadas | Base de verificação/proveniência |

## Avaliação da arquitetura atual vs. agentes de fronteira

O que agentes de fronteira fazem bem: seguir instruções, planejar,
selecionar ferramentas, gerar código novo, autocorrigir com testes,
recuperar contexto relevante.

| Capacidade | Estado no AURIX (main) | Compensação sem GPU/tokens |
|---|---|---|
| Loop de ferramentas | Orchestrator JSON com ferramentas limitadas, propostas revisáveis, verificação opt-in | Já estrutural; falta um provider que o dirija sem modelo |
| Geração de código | n-grama completa padrões; não segue instruções | Recuperação + moldes + testes como oráculo; geração aberta continua o gargalo |
| Recuperação | KnowledgeIndex lexical, search_text, memória SQLite/Postgres | Ranking por estrutura (definição > menção), grafo AST (PR #8) |
| Planejamento | BoundedStudyPlanner (UCT) para estudo; sem planner de tarefas de código | Decomposição fixa auditável por tipo de tarefa |
| Verificação | verify_proposal em worktree descartável, benchmark autônomo/funcional | Independência executor/verificador: quem propõe não aprova |
| Memória | Retrieval com proveniência, candidatos de aprendizagem não verificados | Habilidades verificadas reutilizáveis (IGE-01) |

**Lacuna fechada nesta rodada:** nenhum provider CPU-only conseguia dirigir
o Orchestrator — o n-grama ignora `system` e continua o prompt como código,
então toda tarefa terminava em `invalid_response`. O novo
`StructuredProvider` (`AURIX_PROVIDER=structured`) é uma política
determinística inspect → search → read → resposta extrativa com citações
arquivo:linha. Ele **não gera código**: tarefa de mudança termina em
`need_context` com a evidência e a declaração explícita da limitação.
Medição: `research/cpu-agent-benchmark/` (30/30 vs. 0/30 do n-grama no
loop, tarefas de localização neste repositório; ressalvas no README de lá).

## HPSI no AURIX: caminho técnico (sem integração prematura)

Visão do usuário: o HPSI será uma revolução para quem quer rodar
localmente; se o AURIX der certo, colocamos o HPSI nele.

Como serviria: um container de pesos comprimidos com kernel rápido e
acesso seletivo a blocos permitiria rodar um modelo local maior do que a
RAM confortável, com proveniência/integridade dos pesos — ou seja, o HPSI
atacaria o gargalo de **geração** que estrutura/recuperação não fecham,
mantendo o princípio de verificação (hash do container, validação
incorporada) em vez de confiança cega no arquivo de pesos.

O que falta medir antes de qualquer integração:

1. No HPSI: correção e vantagem prática do kernel sobre dados comprimidos
   (marco atual do projeto é externo ao AURIX; nada aqui depende dele).
2. Interface: formato/container estável, importador (ex.: Safetensors),
   latência de acesso seletivo vs. carga completa, memória residente.
3. No AURIX: um provider atrás da interface atual (`Provider.generate`)
   bastaria — nenhuma mudança no Orchestrator. O critério de entrada é
   benchmark comparável (mesmas tarefas, mesmo orçamento) contra
   structured/ngram/ollama, não promessa de paridade.
4. Independência: o verificador (testes/benchmark) continua fora do
   caminho de geração, com ou sem HPSI.

Marcos que destravam: (a) HPSI comprova kernel+container com medição
própria; (b) AURIX comprova confiabilidade do loop estrutural em tarefas
reais; (c) só então um provider HPSI experimental atrás da interface,
avaliado pelo benchmark existente. Até lá, registrar a direção — que é o
que este documento faz — sem acoplar os projetos.

## Próximos passos especificados (ordem sugerida)

1. Mergear/avaliar PR #8 (REA-Simbólica) como ferramenta de estrutura do
   provider estrutural: ranking por grafo em vez de só lexical.
2. Executar AURIX-IGE-01 (PR #19) em escala mínima: uma habilidade
   verificada, transferência medida em instâncias inéditas.
3. Benchmark de tarefas reais com oráculo de testes (não só localização):
   structured+recuperação vs. modelo local, mesmas tarefas/orçamento.
4. Geração restrita por moldes/slots (PR #11) atrás do verificador:
   candidato só vira proposta se os testes passarem.

> **Atualização 2026-12-11 (passo 2 executado em escala mínima):**
> `research/ige01/` — uma habilidade determinística verificada na aquisição
> e transferência medida em 5 instâncias inéditas (digest distinto imposto):
> 3 corrigidas, 0 regressões, controle negativo intocado, 1 abstenção
> honesta. Contagem sob protocolo, não taxa de generalização.

> **Atualização 2026-12-11 (passo 4 em forma mínima):** `research/slotfill/`
> — moldes de linha + slots recalled, candidato só vira proposta após o
> oráculo aprovar: clamp/slug/calculator 3/3 propostas verificadas
> (68/11/6 candidatos executados). Uma linha só; corpus pequeno escrito
> para a medição, não histórico real.

> **Atualização 2026-12-11 (passo 1, forma independente):** merge do PR #8
> segue não autorizado e nada foi copiado dele; entrou `aurix/tools/ast_index.py`
> (símbolos/imports/calls via AST, grafo de módulos, ciclos, símbolos
> ambíguos) como ferramenta read-only `ast_index` de todos os papéis.
> Neste repo: 115 módulos indexados, 0 ciclos de import internos.

> **Atualização 2026-12-11 (ranking estrutural do slotfill):** o passo
> registrado em `research/slotfill/README.md` foi executado — distância de
> edição estrutural de moldes, valores de slot priorizados pelo escopo,
> busca intercalada e filtro de sintaxe. Corpus real de 50 arquivos, mesmo
> orçamento de 300: clamp `budget_exhausted` → proposta verificada em 21
> candidatos; slug/calculator seguem sem proposta porque os moldes
> necessários não existem nesse corpus (limite de cobertura/composição).
> Sem alegação de paridade: geração continua restrita a reparos de uma
> linha atrás do verificador.

> **Atualização 2026-12-11 (composição de dois moldes no slotfill):** o
> passo registrado em `research/slotfill/README.md` foi executado —
> fragmento doador (`.lower()`, ` + {name}`) inserido num molde base atrás
> do mesmo verificador e do mesmo orçamento de 300, composição aditiva
> (não apaga chamadas da cadeia existente), intenção da docstring
> ranqueando fragmentos e recall estratificado de literais de um
> caractere. Corpus real de 50 arquivos (gerador excluído): clamp 21
> (molde simples), slug `budget_exhausted` → proposta composta verificada
> em 147, calculator `budget_exhausted` → proposta composta em 22. 3/3
> neste benchmark pequeno, com as ressalvas de `research/slotfill/`
> (oráculo conhecido, docstring nomeia a operação do slug); sem alegação
> de paridade.
