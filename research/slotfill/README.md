# Moldes/slots atrás do verificador (2026-12-11)

Origem: `research/cpu-only-agent/README.md`, passo 4 da ordem especificada —
"Geração restrita por moldes/slots (PR #11) atrás do verificador: candidato
só vira proposta se os testes passarem". O PR #11 é draft empilhada; nada foi
copiado dele.

## Mecanismo (`aurix/evaluation/slotfill.py`)

1. **Moldes** extraídos de linhas do corpus: identificadores/números/strings
   viram slots tipados; keywords, operadores e nomes de atributo ficam
   literais (a forma da linha, sem os nomes originais).
2. **Valores de slot** recalled do próprio alvo (identificadores via AST —
   palavras de docstring não poluem) + literais do corpus, limitados e
   determinísticos.
3. **Candidatos** substituem exatamente uma linha (mesmo tipo de statement,
   mesma indentação) e cada um roda os testes-oráculo da instância em
   diretório descartável. Só candidato aprovado vira proposta; baseline já
   verde ⇒ nenhuma busca.

## Resultado medido (`results-2026-12-11.json`, `run.py`)

Corpus de 3 módulos corretos escritos para a medição; alvos com os defeitos
do `benchmarks/autonomous-smoke`:

| Alvo | Status | Candidatos tentados | Linha proposta |
|---|---|---|---|
| clamp | verified_proposal | 18 | `return high` |
| slug | verified_proposal | 6 | `return text.strip().lower().replace(' ', '-')` |
| calculator | verified_proposal | 3 | `return a + b` |

(Contagens atualizadas após o ranking estrutural abaixo; antes eram
21/17/6.)

## Limites

Reparos de uma linha só; estrutura ausente do corpus não pode ser proposta
(recall lexical ≠ correção semântica — quem decide é o verificador, e o
custo é o número de candidatos executados, que cresce com corpus real).
Próximo passo natural: corpus = histórico real do repositório e medição do
custo de busca vs. orçamento do benchmark-oráculo (passo 3).

Atualização (corpus real): com corpus = 50 arquivos Python deste repo
(`corpus_from_workspace`), clamp e slug **estouram o orçamento de 300
candidatos** sem proposta verificada, mesmo com busca em fases (8→64
combinações por molde, linhas `return` primeiro). Resultado negativo
registrado: o ranking atual não escala para corpus real; próximo passo é
ranking de moldes por similaridade estrutural/AST e valores de slot
priorizados pelo escopo, medido contra este mesmo orçamento.

## Ranking estrutural + valores por escopo (2026-12-11, passo executado)

Diagnóstico do estouro: a busca era linha-major (a primeira linha `return`,
já correta, consumia o orçamento em ~97 moldes `return` antes da linha
defeituosa), os valores de slot eram alfabéticos (strings longas do corpus
expulsavam `' '`/`'-'` do pool de 12) e moldes-fragmento sintaticamente
inválidos queimavam execuções do oráculo. Correções, sem mudar o orçamento:

1. Moldes ranqueados por linha por **distância de edição estrutural**
   (tokens do molde vs. linha alvo; slot casa com token do mesmo tipo sem
   custo), depois overlap literal ponderado por IDF e frequência no corpus;
   molde só substitui linha do mesmo tipo de statement.
2. Busca **intercalada** best-first por (rank do molde + índice da
   combinação) entre todas as linhas: nenhuma linha consome o orçamento
   sozinha.
3. Valores de slot priorizados pelo **escopo do alvo** (parâmetros/nomes em
   ordem de fonte, literais do próprio alvo) e depois por frequência no
   corpus.
4. Candidatos sintaticamente inválidos são pulados sem consumir orçamento
   do oráculo (`candidates_skipped_invalid`).

Medição contra o mesmo orçamento de 300 e o mesmo corpus de 50 arquivos
(`run.py --real-corpus`, `results-real-corpus-2026-12-11.json`):

| Alvo | Antes | Depois | Candidatos |
|---|---|---|---|
| clamp | budget_exhausted | **verified_proposal** (`return high`) | 21 |
| slug | budget_exhausted | budget_exhausted | 300 |
| calculator | (não medido) | budget_exhausted | 300 |

Leitura honesta: slug e calculator não falham mais por ranking — os moldes
necessários (`return {name}.strip().lower().replace(...)` e
`return {name} + {name}`) **não existem** no corpus de 50 arquivos, e
nenhum molde presente instancia uma linha que passe no oráculo deles. É
limite de cobertura/composição de moldes, não de busca. Próximo passo
natural: composição de dois moldes (ex.: inserir `.lower()` numa cadeia
existente) atrás do mesmo verificador, ou corpus maior com o mesmo
orçamento — medido, não presumido.

## Composição de dois moldes (2026-12-11, passo executado)

O passo registrado acima foi executado: composição atrás do mesmo
verificador e do mesmo orçamento de 300 candidatos.

Mecanismo (`aurix/evaluation/slotfill.py`):

1. **Fragmentos doadores** extraídos dos moldes do corpus: segmento de
   chamada de atributo (`.lower()`, `.replace({string}, {string})`) ou
   cauda de operador binário (` + {name}`), limitados em tamanho/slots e
   ranqueados por frequência no corpus (top 64 de atributo).
2. **Bases**: o molde da própria linha defeituosa e os 16 moldes do corpus
   melhor ranqueados para ela. O fragmento é inserido antes de uma chamada
   da cadeia existente, anexado ao fim da cadeia/expressão, ou (operador)
   anexado ao fim da expressão.
3. **Composição é aditiva**: o molde composto precisa reter todas as
   chamadas de atributo já presentes na linha defeituosa. Medido: sem isso,
   compostos de substituição (`text.is_symlink().replace(...)`, distância
   estrutural 1) inundam o orçamento e derrubam o `.strip()` existente.
4. **Intenção da docstring**: a docstring do alvo é tratada como
   especificação — fragmento cujo atributo ela nomeia (`lower` em
   "lowercase") é ranqueado à frente de fragmentos estruturalmente
   equivalentes. Intenção só reordena; quem decide continua sendo o
   verificador, e sem docstring a composição ainda funciona (teste).
5. **Recall estratificado**: o pool de strings (mesmo tamanho, 12) reserva
   espaço para literais frequentes de um caractere (separadores genéricos
   como `'-'`), que a frequência global sozinha expulsava do pool no corpus
   real (`'status'` 88× contra `'-'` 11×).
6. Compostos competem no mesmo stream ranqueado e no mesmo orçamento, com
   penalidade de distância estrutural (molde simples vence empates) e
   contagem própria (`composed_candidates_tried`, `proposal_kind`).

Medição, corpus real de 50 arquivos, mesmo orçamento de 300
(`run.py --real-corpus --output results-composed-real-corpus-2026-12-11.json`;
o módulo do próprio gerador é excluído do corpus para os exemplos da sua
docstring não ensinarem a busca, e o oráculo do slug ficou mais estrito —
também exige strip de espaços nas bordas, paridade com a fixture):

| Alvo | Antes | Depois | Candidatos | Tipo |
|---|---|---|---|---|
| clamp | verified_proposal | verified_proposal (`return high`) | 21 | molde simples |
| slug | budget_exhausted | **verified_proposal** (`return text.lower().strip().replace(' ', '-')`) | 147 | composto |
| calculator | budget_exhausted | **verified_proposal** (`return a + b`) | 22 | composto |

Corpus escrito à mão (`results-composed-2026-12-11.json`): 3/3 propostas
verificadas em 18/6/3 candidatos; o slug agora sai por composição antes do
molde simples equivalente (6 candidatos, antes 6 pelo molde simples após o
ranking estrutural; contagens não são comparáveis entre mecanismos sem
ressalva).

Leitura honesta: 3/3 neste benchmark pequeno não é paridade com agentes de
fronteira. São três defeitos de uma linha, com oráculo de testes conhecido,
corpus do próprio repositório e docstring que nomeia a operação faltante no
caso do slug (sem ela, o slug real não foi medido — o flood de fragmentos
equivalentes continua sendo o limite). Composição é um fragmento num molde
base, aditiva; reparos que exigem apagar estrutura, duas inserções ou
várias linhas seguem fora. Próximo passo natural: medir em defeitos reais
de histórico (commits) sem docstring-guia, ou corpus maior com o mesmo
orçamento — medido, não presumido.

## Corpus maior, mesmo orçamento (2026-12-11, passo executado)

O outro passo registrado acima — corpus maior com o mesmo orçamento de
300 candidatos — foi executado (`run.py --real-corpus --corpus-limit N`;
padrão continua 50, ordem determinística da listagem do workspace, então
limites maiores estendem o corpus menor sem reembaralhar; o módulo do
gerador continua excluído):

| Corpus | clamp | slug | calculator |
|---|---|---|---|
| 50 arquivos | 21 | 147 | 22 |
| 100 arquivos | 20 | 201 | 16 |
| 121 arquivos (limite 200; é todo o Python legível do repo) | 23 | 201 | 22 |

(`results-corpus100-2026-12-11.json`, `results-corpus200-2026-12-11.json`;
o corpus de 121 inclui o novo `tests/test_slotfill_research_run.py`. A
linha de 50 reproduziu exatamente as contagens do passo anterior.)

Leitura honesta: **corpus maior não ajudou** — 3/3 continuam verificados
dentro do orçamento, mas o slug, o alvo mais difícil, piorou de 147 para
201 candidatos (+37%): mais moldes/fragmentos equivalentes diluem o
ranking e o flood de fragmentos, já apontado como limite, cresce com o
corpus. clamp e calculator variam sem padrão (20–23 e 16–22), ruído de
ranking nesta escala de 3 alvos. Cobertura deixou de ser o gargalo nestes
alvos; o gargalo é ranking/deduplicação de candidatos equivalentes.
Próximo passo natural continua sendo defeitos reais de histórico sem
docstring-guia; se o corpus crescer de novo, medir junto uma deduplicação
de fragmentos equivalentes — medido, não presumido.

## Ranking por plausibilidade de tipo (2026-12-11, passo executado)

O gargalo registrado acima — ranking/deduplicação de candidatos
equivalentes — foi diagnosticado registrando os candidatos tentados no
corpus de 121 arquivos: o flood do slug era dominado por caudas de
operador compostas sobre uma cadeia que retorna `str`
(`text.strip().replace(' ', ' ') / 'status'`, `... - slugify`) e por
atributos que `str` não tem sobre resultado `str`
(`text.strip().isoformat()`). Correção, mesmo orçamento de 300 e mesmo
verificador: candidato estaticamente implausível para um valor
`str`/`bytes` embutido (literal ou cadeia `strip`/`lower`/`replace` etc.)
é **rebaixado** para depois de todo candidato plausível — nunca excluído,
porque uma classe customizada poderia definir essas operações; quem
decide continua sendo o verificador. Expressões de tipo desconhecido
nunca são marcadas. Contagem nova no resultado:
`type_implausible_candidates_tried` (0 nas medições abaixo: nenhum
implausível precisou ser executado antes da proposta verificada).

Medição, mesmo protocolo (`run.py --real-corpus --corpus-limit N`; o
corpus inclui o novo teste desta mudança, o módulo do gerador continua
excluído):

| Corpus | clamp | slug | calculator |
|---|---|---|---|
| 50 arquivos | 21 → 21 | 147 → **86** | 22 → 22 |
| 100 arquivos | 20 → 20 | 201 → **106** | 16 → 16 |
| 121 arquivos (limite 200) | 23 → 23 | 201 → **106** | 22 → 22 |

Corpus escrito à mão inalterado (18/6/3). Arquivos:
`results-type-ranking-corpus50-2026-12-11.json`,
`results-type-ranking-corpus200-2026-12-11.json` (a linha de 100 foi
medida na mesma execução, sem arquivo próprio).

Leitura honesta: o slug melhorou ~41–47% em candidatos, mas continua o
alvo caro (86–106) — o restante do flood é plausível para `str`
(`+ nome`, `* inteiro`, `%`, combinações de literais do pool) e não é
removível por tipo. clamp e calculator não mudaram, como esperado (sem
cadeia de texto conhecida). São 3 alvos de uma linha com docstring-guia;
isto não é paridade com agentes de fronteira nem evidência em defeitos
reais. Próximo passo natural continua sendo defeitos reais de histórico
sem docstring-guia, medido contra o mesmo orçamento.

## Deduplicação de candidatos equivalentes (2026-12-11, passo executado)

O gargalo registrado acima foi atacado registrando os candidatos tentados:
22 dos 86–106 candidatos do slug eram **equivalentes a um já tentado** —
o mesmo reparo alcançado por moldes/fragmentos diferentes
(`lower().strip().replace(...)`, `strip().lower().replace(...)` e
`strip().replace(...).lower()` são um candidato só), caudas identidade
(`replace(' ', ' ')`, `* 1`, `+ ''` em cadeia de texto) e uma cópia da
linha original defeituosa com aspas trocadas. Correção, mesmo orçamento de
300 e mesmo verificador: cada candidato é canonicalizado (dump da AST
após reescritas que preservam o valor para `str`/`bytes`/número builtin —
`replace(x, x)` identidade em cadeia de texto conhecida, `strip`/caixa
idempotentes duplicados, comutação `strip`↔caixa sem argumento, caixa
movida para dentro de `replace` com literais já invariantes à caixa,
`* 1`, `+ ''` em texto conhecido; `+ 0` fica fora porque levanta para
`str`) e duplicata canônica de candidato já tentado — ou da linha
original, cujo baseline já falhou — é pulada sem consumir orçamento do
oráculo, contada em `candidates_skipped_equivalent`. Fragmentos doadores
já eram únicos por forma; a duplicação estava no candidato instanciado.

Medição, mesmo protocolo (`PYTHONPATH=. python research/slotfill/run.py
--real-corpus --corpus-limit N`; o corpus inclui o novo teste desta
mudança, o módulo do gerador continua excluído):

| Corpus | clamp | slug | calculator |
|---|---|---|---|
| 50 arquivos | 21 → 21 | 86 → **63** | 22 → 22 |
| 100 arquivos | 20 → 20 | 106 → **83** | 16 → 16 |
| 121 arquivos (limite 200) | 23 → 23 | 106 → **83** | 22 → 22 |

Corpus escrito à mão: slug 6 → 4, clamp/calculator inalterados (18/3).
Arquivos: `results-dedup-corpus50-2026-12-11.json`,
`results-dedup-corpus100-2026-12-11.json`,
`results-dedup-corpus200-2026-12-11.json`,
`results-dedup-handwritten-2026-12-11.json`. Nos três corpora reais o
slug pulou exatamente 23 equivalentes (22 duplicatas + a cópia da linha
original) e nenhuma outra contagem mudou.

Leitura honesta: ganho real mas limitado ao flood de cadeias de texto —
clamp e calculator não tinham duplicatas canônicas antes da proposta
(o único duplicata do calculator era via `+ 0`, excluído de propósito).
A equivalência assume semântica builtin de `str`/`bytes`/número; uma
classe customizada que distinga `strip().lower()` de `lower().strip()`
teria o segundo candidato pulado, não apenas rebaixado — é o custo
registrado da deduplicação, ao contrário do rebaixamento por tipo. São
3 alvos de uma linha com docstring-guia; isto não é paridade com agentes
de fronteira nem evidência em defeitos reais — esse passo foi executado
em paralelo e está registrado na seção seguinte (0/3; o gargalo lá é
localização da linha, que esta deduplicação não ataca: remedindo os três
alvos de histórico com a deduplicação ativa, continuam 0/3
`budget_exhausted` em 300, com 36/0/0 equivalentes pulados —
`results-history-dedup-2026-12-11.json`).

## Defeitos reais de histórico, sem docstring-guia (2026-12-11, passo executado)

O passo registrado acima foi executado (`run_history.py`,
`results-history-2026-12-11.json`): três correções reais de uma linha deste
repositório, código pai extraído verbatim (função + constantes/helpers) com
docstrings removidas, oráculo escrito a partir da semântica da correção
(setting de oráculo conhecido, declarado), corpus real de 50 arquivos com o
gerador e o arquivo do próprio alvo excluídos por instância, mesmo orçamento
de 300 candidatos. Gate em `tests/test_slotfill_history_run.py`: baseline
falha no oráculo e a correção conhecida passa, nos três.

| Alvo (commit da correção) | Status | Candidatos | Compostos tentados |
|---|---|---|---|
| `_is_ignored` case-insensitive (da4714e) | budget_exhausted | 300 | 69 |
| `hunks` `check=False`→`True` (d1a4ddb) | budget_exhausted | 300 | 90 |
| `snapshot_path`→`snapshot_name` (a9c96a9) | budget_exhausted | 300 | 40 |

Leitura honesta: **0/3 em defeitos reais**, contra 3/3 nos alvos sintéticos
de uma função curta com docstring-guia. Funções reais têm muitas linhas
candidatas e o ranking best-first dilui o orçamento entre elas; sem a
docstring nomeando a operação, nada prioriza a linha defeituosa. Isto não
refuta o mecanismo atrás do verificador (nenhuma proposta errada foi
emitida), mas mostra que localização da linha é o gargalo, não geração.
A medição também achou um bug real do gerador: parte literal `"{"` (linha
de set/dict) era confundida com slot e quebrava a instanciação com
`IndexError`; corrigido com checagem exata dos três slots e teste de
regressão. Próximo passo natural: localização de linha defeituosa antes da
geração (ex.: linhas cobertas pelo teste que falha / espectro), medido
contra estes mesmos três alvos e orçamento — medido, não presumido.

## Localização por espectro (2026-12-11, passo executado)

O passo registrado acima foi executado: antes da geração, cada teste do
oráculo roda uma vez sobre o baseline sob `sys.settrace` (módulos
reimportados por teste, para monkeypatch não poluir a cobertura do
seguinte), e cada linha do alvo recebe escore de suspeição de Ochiai.
Candidato de linha com escore `s` carrega penalidade de ranking
`round((1 - s) * 32)`; linha não coberta por nenhum teste que falha é
rebaixada, nunca excluída (condição errada pode impedir a própria linha
defeituosa de executar), e qualquer falha de tracing volta à ordenação
sem localização. Com um único teste que falha — os três alvos reais —
o espectro degenera para a cobertura desse teste, declarado. Novos
campos no resultado: `spectrum_failing_tests`, `spectrum_passing_tests`,
`localized_lines`.

Medição, mesmo protocolo e orçamento de 300, sobre a deduplicação de
equivalentes (`results-history-localization-2026-12-11.json`; baseline
só com dedup, medido na mesma sessão: também 0/3, compostos 79/90/40):

| Alvo | Linhas localizadas | Status | Compostos tentados |
|---|---|---|---|
| `_is_ignored` case-insensitive | 1 | budget_exhausted (300) | 300 |
| `hunks` `check=False`→`True` | 13 | budget_exhausted (300) | 36 |
| `snapshot_path`→`snapshot_name` | 11 | budget_exhausted (300) | 68 |

Sem regressão nos sintéticos (corpus real de 50 arquivos): clamp 21,
slug 63, calculator 22 — idênticos à medição só com dedup, como
esperado quando o teste que falha cobre todas as linhas candidatas.

Leitura honesta: **continua 0/3; localização sozinha não destrava**.
Ela fez o que promete — no `_is_ignored` os 300 candidatos foram para a
única linha localizada, a defeituosa — e isso expôs o próximo gargalo,
agora de geração, diagnosticado nos três alvos: (1) `_is_ignored`: a
correção (`part.lower() in ...`) exige inserir o fragmento **dentro**
da compreensão; a composição atual só anexa após `any(...)` ou antes de
chamada de cadeia existente, então a correção nem é expressível;
(2) `snapshot_name`: o literal `'snapshot_name'` não está no pool de
recall (12 literais do próprio alvo o enchem) e o gerador não inventa
literal — ele só existe no teste que falha; (3) `hunks`: a forma
`check=True` é expressível, mas o ranking dentro das 13 linhas
localizadas não a alcança em 300. Próximo passo natural: geração em
posições internas de expressão (inserção de fragmento após slot de nome
dentro de compreensão/chamada) e recall de literais do teste que falha,
medidos contra estes mesmos três alvos e orçamento — medido, não
presumido. Nenhuma proposta errada foi emitida; o verificador continua
sendo o único juiz.

## Geração interna + recall do teste (2026-12-11, passo executado)

O passo registrado acima foi executado, em três partes: (1) a composição
também insere fragmento de atributo após slot `{name}` interno à
expressão (elemento de compreensão, argumento, operando) — só no molde
da própria linha-alvo, porque habilitar em todos os moldes-base do
corpus inundou o slug no corpus real (63 → budget_exhausted, compostos
254/300); (2) literais dos `assert` do oráculo entram no pool de recall
com reserva limitada **além** do teto de 12, sem deslocar nada já
medido — intercalar na cabeça custou +28 candidatos no fixture de
demotion de tipo e reservar a cauda deslocou o `'-'` do slug (de novo
budget_exhausted); (3) candidatos **ancorados** de uma edição editam a
linha original no lugar — inserir fragmento sem slots após nome
elegível ou substituir literal por literal de assert — preservando
todos os outros tokens/valores, num tier de edição mínima. A âncora é
necessária porque a instanciação de molde re-sorteia todos os slots:
os valores originais de uma linha com vários slots são inalcançáveis
dentro do teto de combinações por molde. Novo campo:
`anchored_candidates_tried`; novo `proposal_kind`: `anchored_edit`.

Medição, mesmo protocolo e orçamento de 300
(`results-history-generation-2026-12-11.json`; baseline só com
localização: 0/3):

| Alvo | Status | Candidatos | Ancorados tentados |
|---|---|---|---|
| `_is_ignored` case-insensitive | **verified_proposal** | 69 | 6 |
| `hunks` `check=False`→`True` | budget_exhausted (300) | 300 | 7 |
| `snapshot_path`→`snapshot_name` | budget_exhausted (300) | 300 | 16 |

A proposta verificada é exatamente a edição interna diagnosticada:
`return any(part.lower() in IGNORED_DIRS for part in relative.parts)`.
Sem regressão de status nos sintéticos com corpus real de 50 arquivos
(`results-generation-real-corpus-2026-12-11.json`): clamp 21,
calculator 22 (idênticos) e slug 69 (63 antes; +6 é o custo medido dos
candidatos ancorados/de teste competindo no mesmo orçamento).

Leitura honesta: **1/3 em defeitos reais** (era 0/3), n=3, sem alegação
de generalização nem paridade. Os dois restantes expõem o próximo
gargalo, ainda de geração/ranking: (1) `snapshot_name` exige **duas**
edições coordenadas (chave `'snapshot_name'` **e** `str(root)` →
`root.name`); a substituição ancorada alcança a chave e o literal está
no pool, mas nenhuma edição única passa e o molde
`{string}: {name}.name,` não é alcançado em 300 entre as 11 linhas
localizadas; (2) `hunks` é uma troca de literal booleano
(`check=False`→`True`), expressível por molde, mas o ranking entre as
13 linhas localizadas não a alcança — edição ancorada de troca de
booleano/operador é o vizinho de uma edição que falta. Próximo passo
natural: vizinhos ancorados de troca (booleano, operador de comparação)
e/ou composição de duas edições ancoradas, medidos contra estes mesmos
três alvos e orçamento — medido, não presumido. Nenhuma proposta errada
foi emitida; o verificador continua sendo o único juiz.

## Vizinhos ancorados de troca (2026-12-11, passo executado)

O passo registrado acima foi executado na metade da troca: vizinhos
ancorados de um token — booleano (`True`↔`False`) e operador de
comparação (complemento primeiro, depois o vizinho de fronteira
`<`→`<=` etc., o erro off-by-one) — preservando todos os outros
tokens e sem reescrever dentro de literal string. A medição expôs um
segundo gargalo, de ranking: com as trocas no mesmo tier ancorado
(rank 6) das inserções/substituições, o `check=True` do `hunks`
continuava inalcançável em 300 (só 7 ancorados tentados entre as 13
linhas localizadas; a troca era o 3º ancorado da linha defeituosa e a
diagonal molde×combinação das outras linhas consumia o orçamento).
Como trocas são finitas e sem doador — o prior de uma edição mais
forte — elas ganharam tier próprio mais cedo (rank 2); inserções e
substituições seguem no rank 6. O rank foi escolhido medindo: rank 6
global não alcança, rank 0 global custou +10/+6 nos sintéticos
(clamp/slug), troca-sozinha em rank 2 custa +1 no clamp e nada nos
outros dois.

Medição, mesmo protocolo e orçamento de 300
(`results-history-swap-2026-12-11.json`; baseline geração interna:
1/3):

| Alvo | Status | Candidatos | Ancorados tentados |
|---|---|---|---|
| `_is_ignored` case-insensitive | **verified_proposal** | 69 | 6 |
| `hunks` `check=False`→`True` | **verified_proposal** | 128 | 3 |
| `snapshot_path`→`snapshot_name` | budget_exhausted (300) | 300 | 17 |

Sem regressão de status nos sintéticos com corpus real de 50 arquivos
(`results-swap-real-corpus-2026-12-11.json`): clamp 22 (21 antes; +1 é
o custo medido de uma troca tentada), slug 69 e calculator 22
(idênticos).

Leitura honesta: **2/3 em defeitos reais** (era 1/3), n=3, sem alegação
de generalização nem paridade; o rank 2 foi calibrado nestes mesmos
alvos, o que é ajuste ao benchmark divulgado, não evidência fora dele.
O restante (`snapshot_name`) segue exigindo duas edições coordenadas
(chave `'snapshot_name'` **e** `str(root)` → `root.name`); próximo
passo natural: composição de duas edições ancoradas, medida contra
estes mesmos três alvos e orçamento — medido, não presumido. Nenhuma
proposta errada foi emitida; o verificador continua sendo o único juiz.

## Composição de duas edições ancoradas (2026-12-11, passo executado)

O passo registrado acima foi executado: pares de edições ancoradas
não-sobrepostas na mesma linha, ordenados diagonalmente pela soma dos
ranks das duas edições na lista de uma edição (limitados a 64/linha),
competindo no mesmo tier das edições simples (rank 6; em empate, a
simples vem primeiro). Três peças de suporte, todas medidas:
(1) inserção ancorada também aceita fragmento doador de **acesso a
atributo** sem chamada (`.name`, `.parts`), extraído dos moldes do
corpus — sem isso `root.name` nem era vizinho ancorado; acesso só entra
na composição ancorada, não na de moldes, e ordena depois das chamadas
de atributo salvo quando nomeado pela intenção (intercalar por
frequência atrasou o `.lower()` e custou +27 candidatos no
`_is_ignored`, 69→96); (2) intenção ancorada também vem de literais de
assert **com forma de identificador** (`snapshot_name` nomeia `name`;
valor esperado em texto livre, como `'hello-world'` ou caminho, não
nomeia operação e não é intenção), só reordenando fragmentos ancorados,
não a composição de moldes; (3) **duas substituições de literal de
assert nunca pareiam** — medido, `replace('Hello World',
'hello-world')` memoriza entrada/saída do oráculo em vez de reparar;
duas renomeações de chave na mesma linha são o custo declarado. Novo
campo: `anchored_pair_candidates_tried`; novo `proposal_kind`:
`anchored_pair`. Rank calibrado nestes alvos, declarado: rank 10 nunca
alcança o par do `snapshot_name` em 300 (0 pares tentados), rank 6
alcança em 267.

Medição, mesmo protocolo e orçamento de 300
(`results-history-pairs-2026-12-11.json`; baseline vizinhos de troca:
2/3):

| Alvo | Status | Candidatos | Pares tentados |
|---|---|---|---|
| `_is_ignored` case-insensitive | **verified_proposal** | 69 | 0 |
| `hunks` `check=False`→`True` | **verified_proposal** | 128 | 0 |
| `snapshot_path`→`snapshot_name` | **verified_proposal** | 267 | 11 |

A proposta é `'snapshot_name': str(root.name),` — equivalente à
correção conhecida (`root.name`) sob o oráculo, com o `str(...)`
original preservado pela âncora. Sem regressão de status nos sintéticos
com corpus real de 50 arquivos (`results-pairs-real-corpus-2026-12-11.json`):
clamp 22 (idêntico), slug 79 (69 antes; +10 é o custo medido dos pares
competindo no mesmo orçamento) e calculator 23 (22 antes; +1 ancorado).
Corpus escrito à mão idêntico à main (26/4/3;
`results-pairs-handwritten-2026-12-11.json`). O fixture de demotion de
tipo foi de 37 para 41 candidatos (limiar do teste ajustado com o custo
registrado).

Leitura honesta: **3/3 em defeitos reais** (era 2/3), n=3, sem alegação
de generalização nem paridade; rank, intenção por literal de assert e
a exclusão literal+literal foram calibrados nestes mesmos alvos e
fixtures, o que é ajuste ao benchmark divulgado, não evidência fora
dele. O `snapshot_name` em 267/300 tem margem pequena — deriva do
corpus pode empurrá-lo para fora do orçamento. Próximo passo natural:
mais defeitos reais de histórico (n maior, sem calibrar neles) para
medir se 3/3 se sustenta, ou redução do flood de pares que custa +10
no slug — medido, não presumido. Nenhuma proposta errada foi emitida;
o verificador continua sendo o único juiz.

## Held-out: mais três defeitos reais, sem calibrar (2026-12-11)

O passo acima foi executado: três defeitos reais novos entraram em
`run_history.py` **sem nenhuma mudança no gerador, ranking ou
orçamento** (corpus 50, orçamento 300, mesmo protocolo;
`results-history-n6-2026-12-11.json`):

- `hunks-patch-4759e9f`: falta `"-p"` no `git log` (inserção de
  elemento em lista literal).
- `jsonl-newline-6f769b7`: escreve `"\\n"` literal em vez de newline
  (troca de literal string com escape).
- `candidate-cap-98d882f`: teto `100` em vez de `500` (troca de
  literal numérico; linha verbatim, wrapper mínimo declarado, os dois
  arquivos com a linha corrigida excluídos do corpus).

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| `_is_ignored` case-insensitive | calibrado | **verified_proposal** | 69 |
| `hunks` `check=False`→`True` | calibrado | **verified_proposal** | 128 |
| `snapshot_path`→`snapshot_name` | calibrado | **verified_proposal** | 267 |
| `hunks` sem `"-p"` | held-out | `budget_exhausted` | 300 |
| JSONL `"\\n"` literal | held-out | `budget_exhausted` | 300 |
| teto `100`→`500` | held-out | `budget_exhausted` | 300 |

Leitura honesta: **3/3 não se sustentou fora da calibração — held-out
0/3, total 3/6.** Os três calibrados reproduzem exatamente os
contadores anteriores (69/128/267), então não é deriva: é o limite
real dos mecanismos atuais. Os três held-out são justamente formas
que o gerador não produz ou não ranqueia no orçamento: inserção de
elemento em lista, troca de literal com escape e troca de literal
numérico vindo do assert. Nenhuma proposta errada foi emitida
(abstenção por orçamento nos três).

Higiene de oráculo registrada: a primeira versão do oráculo do
`hunks-patch` só exigia `"-p"` no comando e aceitou duas propostas
semanticamente erradas (`['-p', "-C", ...]` sem `"git"`, depois
`["git", '-p', repo, ...]` sem `"-C"`). O oráculo foi fortalecido
para a semântica da correção (`git -C repo log` + `"-p"` depois de
`log`) e a medição refeita inteira — é a rodada da tabela acima.
Oráculo fraco fabrica acerto; o gate
`tests/test_slotfill_history_run.py` agora cobre os 6 (defeituoso
falha, correção conhecida passa, sem docstring-guia).

Próximo passo natural: mecanismo geral de edição ancorada de
literais (inserir elemento de lista a partir de literal do teste;
substituir literal numérico/string por literal do assert),
medido nestes três como **calibração declarada** e depois em novos
held-out — sem reapresentar estes como evidência fora da calibração.

## Edição ancorada de literais: calibração declarada nos três held-out (2026-12-11)

O passo acima foi executado: `_literal_edit_candidates` entra como stream
próprio (rank 3, atrás das trocas rank 2), três formas finitas, resto da
linha verbatim: (1) variante de escape de literal string (interpretar um
nível de escapes ou dobrá-los); (2) substituir literal numérico por número
de assert do oráculo; (3) inserir literal de assert como elemento novo de
lista/tupla/set da linha (após cada elemento, depois antes do primeiro),
pulando valores já presentes na linha em qualquer forma de token e só com
tipo compatível com os elementos constantes da coleção. Limite de 8
literais de assert por tipo e 32 candidatos por linha. Mesmo protocolo
(corpus 50, orçamento 300; `results-history-literal-2026-12-11.json`):

| Alvo | Status | Candidatos |
|---|---|---|
| `_is_ignored` | **verified_proposal** | 69 |
| `hunks` `check` | **verified_proposal** | 130 (era 128; custo medido) |
| `snapshot_name` | **verified_proposal** | 267 |
| `hunks` sem `"-p"` | **verified_proposal** | 101 |
| JSONL `"\\n"` literal | **verified_proposal** | 12 |
| teto `100`→`500` | **verified_proposal** | 47 |

Leitura honesta: **6/6, mas os três últimos são calibração declarada** —
o mecanismo foi desenhado a partir deles, então isto não é evidência fora
da calibração; o held-out 0/3 anterior continua sendo a medição válida de
generalização. Sintéticos com corpus real 50
(`results-literal-real-corpus-2026-12-11.json`): clamp 22 (igual), slug
89 (era 79; +10 de competição do stream novo), calculator 16 (era 23).
Nenhuma proposta errada emitida. Próximo passo natural: novos defeitos
reais de histórico como held-out deste mecanismo, sem calibrar neles —
só isso mede se 6/6 se sustenta.

## Held-out rodada 2: três defeitos novos, sem calibrar (2026-12-11)

O próximo passo acima foi executado sem tocar gerador, ranking ou
orçamento (corpus 50, orçamento 300, mesmo protocolo;
`results-history-n9-2026-12-11.json`). Seleção declarada: commits de
fix reais ainda não usados, núcleo de uma linha, arquivos distintos:

- `extension-case-5b1e9e4`: extensão case-sensitive (só a linha de
  extensão do commit, wrapper mínimo declarado).
- `sensitive-patch-c76b64c`: predicado de sensibilidade incompleto em
  vez da política `_is_sensitive` (helper como scaffold declarado;
  `patches.py` e `workspace.py` fora do corpus).
- `origin-credentials-41742f6`: `origin_url` sem passar por
  `safe_origin` (helper do próprio commit como scaffold; função
  reduzida ao campo origin, `git` injetado).

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| 6 anteriores | calibrados | **verified_proposal** | 69/130/267/101/12/47 |
| extensão case | held-out r2 | `budget_exhausted` | 300 |
| sensível patch | held-out r2 | `budget_exhausted` | 300 |
| origin credenciais | held-out r2 | `budget_exhausted` | 300 |

Leitura honesta: **held-out rodada 2 = 0/3; total 6/9, held-out
acumulado 0/6.** Os 6 calibrados reproduzem exatamente os contadores
do PR de literais, sem deriva. Nenhuma proposta errada (abstenção por
orçamento nos três). As formas que faltam agora são outras: envolver
subexpressão em chamada de helper em escopo (`safe_origin(origin)`),
substituir predicado booleano por chamada de helper
(`_is_sensitive(Path(...))`) e normalizar caixa dos dois lados da
comparação de extensão. Próximo passo natural: stream geral de
"chamada de helper em escopo" (envolver/substituir), medido nestes
três como **calibração declarada** e depois em held-out rodada 3 —
sem reapresentar estes como evidência fora da calibração. O gate
`tests/test_slotfill_history_run.py` cobre os 9 (defeituoso falha,
correção conhecida passa, sem docstring-guia).

## Helper em escopo: calibração declarada nos três held-out r2 (2026-12-12)

O passo acima foi executado: `_helper_edit_candidates` entra como stream
próprio (rank 4, atrás dos literais rank 3), três formas finitas, resto da
linha verbatim: (1) envolver subexpressão em chamada de helper de um
argumento definido no próprio alvo (`origin` → `safe_origin(origin)`,
spans menores primeiro); (2) substituir predicado (`BoolOp`/`Compare`)
ou a expressão inteira por chamada do helper sobre subexpressão contida
(predicado incompleto → `_is_sensitive(Path(header_path))`); (3)
normalizar caixa dos dois lados de `endswith`/`startswith`/membership
(`name.lower().endswith(tuple(item.lower() for item in extensions))`,
`lower` depois `casefold`). A função envolvente nunca é helper da
própria linha (sem autorrecursão), callable importado não é chutado
(aridade desconhecida) e o limite é 48 candidatos/linha, 8 helpers.
Novo campo: `helper_candidates_tried`; novo `proposal_kind`:
`helper_edit`. Mesmo protocolo (corpus 50, orçamento 300;
`results-history-n12-2026-12-12.json`):

| Alvo | Status | Candidatos | Helper tentados |
|---|---|---|---|
| 6 anteriores | **verified_proposal** | 10/130/273/101/12/47 | 1/0/6/0/0/0 |
| extensão case | **verified_proposal** | 19 | 1 |
| sensível patch | **verified_proposal** | 208 | 15 |
| origin credenciais | **verified_proposal** | 18 | 1 |

Leitura honesta: **9/9, mas os três últimos são calibração declarada** —
o mecanismo foi desenhado a partir deles, então isto não é evidência
fora da calibração; o held-out r2 0/3 anterior continua sendo a
medição válida de generalização da rodada. Sintéticos com corpus real
50 (`results-helper-real-corpus-2026-12-12.json`): clamp 22, slug 89,
calculator 16 — idênticos à rodada de literais, sem regressão nem
custo. Nos 6 anteriores, o stream novo encurtou o `_is_ignored`
(69→10, normalização dos dois lados) e custou +6 no `snapshot_name`
(267→273, competição medida); os demais idênticos. Nenhuma proposta errada emitida.
Próximo passo natural: novos defeitos reais de histórico como held-out
deste mecanismo, sem calibrar neles.

## Held-out rodada 3: três defeitos novos, sem calibrar (2026-12-12)

O próximo passo acima foi executado sem tocar gerador, ranking ou
orçamento (corpus 50, orçamento 300, mesmo protocolo;
`results-history-n12-2026-12-12.json`). Seleção declarada: commits de
fix reais ainda não usados, núcleo de uma linha, arquivos distintos:

- `origin-query-7c95611`: query/fragmento mantidos no `safe_origin`
  (função verbatim sem docstring; oráculo cobre o núcleo da linha de
  retorno com credenciais — o commit também removeu o early-return
  sem credenciais, divulgado).
- `ssrf-port-c1132dc`: `parsed.port or expected_port` reinterpreta
  `:0` explícito como porta padrão (linha verbatim, wrapper mínimo
  declarado).
- `ollama-url-12958b3`: base URL sem passar por
  `validate_provider_base_url` (helper do próprio commit como scaffold
  verbatim sem docstring; linha defeituosa em wrapper mínimo
  declarado; `ollama.py` e `_http.py` fora do corpus).

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| 9 anteriores | calibrados | **verified_proposal** | 10/130/273/101/12/47/19/208/18 |
| origin query | held-out r3 | `budget_exhausted` | 300 |
| ssrf port | held-out r3 | `budget_exhausted` | 300 |
| ollama url | held-out r3 | `budget_exhausted` | 300 |

Leitura honesta: **held-out rodada 3 = 0/3; total 9/12, held-out
acumulado 0/9.** Os 9 calibrados reproduzem na mesma rodada
(`results-history-n12-2026-12-12.json`). Nenhuma proposta errada
(abstenção por orçamento nos três), n pequeno, sem alegação de
paridade nem generalização. As formas que faltam agora são outras:
substituir atributo por literal vazio na tupla de retorno
(`parsed.query` → `''`), condicional `is None` no lugar de `or`, e
helper com keyword obrigatória (`label='Ollama'` — aridade fora do
stream de um argumento). Próximo passo natural: uma dessas formas
como **calibração declarada** nestes três e depois held-out rodada 4 —
sem reapresentar estes como evidência fora da calibração. O gate
`tests/test_slotfill_history_run.py` cobre os 12 (defeituoso falha,
correção conhecida passa, sem docstring-guia).

## Diagnóstico do held-out 0/9: geração, não ranking/orçamento (2026-12-12)

Sem calibrar: o stream completo dos três casos da rodada 3 foi
enumerado com o oráculo stubado (só a ordem de consumo de orçamento;
orçamento maior só como diagnóstico, não como claim):

| Caso r3 | Stream enumerado | Candidato correto |
|---|---|---|
| `ssrf-port` | 46.999 (exaustão) | ausente — nenhum `port = ... is None ...` |
| `origin-query` | 20.000 (66× o orçamento) | ausente — nenhum `urlunsplit((..., parsed.path, '', ''))`; candidatos `urlunsplit` começam na posição 34 |
| `ollama-url` | 20.000 (66× o orçamento) | ausente — zero chamadas a `validate_provider_base_url` |

Leitura honesta: **o gargalo do 0/9 acumulado é geração, não ranking
nem orçamento.** Nas três rodadas, a forma da correção simplesmente
não era produzida por nenhum stream (r1: literais ancorados; r2:
helper em escopo; r3: as três formas abaixo); aumentar o orçamento
não encontra o que não é gerado, e a linha defeituosa é alcançada
cedo. As formas que faltam na r3 são heterogêneas: (a) toggle
falsy-vs-`None` (`a or b` → `a if a is not None else b`); (b)
substituição de subexpressão por constante vazia, em par
(`parsed.query`/`parsed.fragment` → `''`); (c) helper com keyword
obrigatória (`label=...`), cujo valor não é derivável do alvo.

Só (a) foi implementada, como **calibração declarada em um caso**: é
forma geral clássica do Python (falsy válido vs `None`), finita e sem
doador — `_none_default_candidates`, rank 5, operando esquerdo sem
chamada (nunca avalia chamada duas vezes), toggle nos dois sentidos,
limite 8/linha. (b) e (c) foram diagnosticadas e deliberadamente não
ajustadas: (c) exigiria inventar o valor da keyword e (b) um par de
substituições por constante desenhado para este caso. Mesmo protocolo
(corpus 50, orçamento 300;
`results-history-n12-none-default-2026-12-12.json`):

| Alvo | Status | Candidatos |
|---|---|---|
| 9 calibrados anteriores | **verified_proposal** | 10/130/273/101/12/47/19/208/18 (idênticos) |
| `ssrf-port` | **verified_proposal** | 43 |
| `origin-query` | `budget_exhausted` | 300 |
| `ollama-url` | `budget_exhausted` | 300 |

Total **10/12**; held-out acumulado continua **0/9** como medição de
generalização (o `ssrf-port` agora é calibração declarada, não
evidência fora dela). Sintéticos com corpus real 50
(`results-none-default-real-corpus-2026-12-12.json`): clamp 22, slug
89, calculator 16 — idênticos, sem custo. Nenhuma proposta errada
(abstenção nos dois restantes). Próximo passo natural: held-out
rodada 4 com defeitos novos, sem calibrar — e, se (b)/(c) forem
atacadas um dia, como forma geral declarada antes de medir, não como
ajuste a estes dois casos.

## Held-out rodada 4: três defeitos novos, sem calibrar (2026-12-12)

O próximo passo acima foi executado sem tocar gerador, ranking ou
orçamento (hash de `slotfill.py` idêntico antes/depois; corpus 50,
orçamento 300, mesmo protocolo;
`results-history-n15-2026-12-12.json`). Seleção declarada, por regra
e em ordem de commit, não por forma de reparo: commits de fix reais
ainda não usados, núcleo de uma linha, arquivos distintos de todos
os anteriores. Pulados pela regra: `e4eb0fb` (mesmo arquivo do
`fa7bb5f`, `rea.py`) e `502ba2f` (contador/`break` adicionados, sem
núcleo defeituoso de uma linha).

- `rea-descendant-fa7bb5f`: guarda `process.poll() is None and (...)`
  vazava descendentes quando o filho direto já tinha saído (linha
  verbatim, wrapper mínimo declarado).
- `knowledge-sensitive-ac7da5f`: indexação sem a política de
  sensível/ignorado do workspace (linha de exclusão verbatim,
  `policy_path` e helpers de política compactos como scaffold
  declarado; correção conhecida combina a política na mesma linha
  de condição — o commit a escreveu como `if` separado).
- `command-allowlist-114c105`: allowlist por prefixo deixava passar
  `ruff check --fix`/`pytest -p <plugin>` (linha e `DEFAULT_ALLOWED`
  verbatim, wrapper mínimo declarado).

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| 10 calibrados | calibrados | **verified_proposal** | 10/130/273/101/12/47/19/208/18/43 (idênticos) |
| `origin-query`, `ollama-url` | diagnosticados, não ajustados | `budget_exhausted` | 300/300 |
| rea descendente | held-out r4 | `budget_exhausted` | 300 |
| knowledge sensível | held-out r4 | `budget_exhausted` | 300 |
| allowlist exata | held-out r4 | `budget_exhausted` | 300 |

Leitura honesta: **held-out rodada 4 = 0/3; total 10/15, held-out
acumulado 0/12.** Acerto 0, abstenção 3 (orçamento), proposta errada
0. Os 10 calibrados reproduzem exatamente os contadores anteriores
na mesma rodada, sem deriva.

Diagnóstico de geração dos três (stream enumerado com oráculo
stubado até 20.000 candidatos = 66× o orçamento, só como
diagnóstico, não como claim): a correção conhecida — e variantes
semânticas próximas — **não é gerada** em nenhum dos três, e a linha
defeituosa é alcançada cedo (candidatos nela a partir das posições
3/77/15; linhas localizadas 4/11/4). Não é ranking nem orçamento:

| Caso r4 | Stream enumerado | Candidato correto |
|---|---|---|
| `rea-descendant` | 20.000 | ausente — nenhum remove o conjunto `process.poll() is None and`; 6.582 candidatos mantêm `poll()` |
| `knowledge-sensitive` | 20.000 | ausente — zero `_is_sensitive(policy_path)`/`_is_ignored(policy_path)`; chamadas de helper existem (43/37), nunca como disjunto novo da condição existente |
| `command-allowlist` | 20.000 | ausente — zero `tuple(argv)` exato e zero `not in allowed`; o `argv in allowed` presente é `for argv in allowed` de gerador |

As três formas que faltam são de **deleção/simplificação e extensão
de condição**, família que nenhum stream atual produz: (a) remover
um conjunto da guarda (`A and B` → `B`); (b) acrescentar disjunto
de chamada de helper a predicado existente (`P` → `P or helper(x)`,
aqui em par); (c) simplificar `any(prefixo...)` para membership
exata (`tuple(argv) not in allowed`). Nenhuma foi ajustada a estes
casos. Próximo passo natural: uma dessas famílias como forma geral
declarada **antes** de medir (deleção de subexpressão é a candidata
mais finita e sem doador: cobre (a) e parte de (c)), calibrada
declaradamente nestes três e depois held-out rodada 5 — sem
reapresentar estes como evidência fora da calibração. O gate
`tests/test_slotfill_history_run.py` cobre os 15 (defeituoso falha,
correção conhecida passa, sem docstring-guia).

## Deleção de subexpressão: calibração declarada na r4 + held-out r5 (2026-12-12)

A forma geral foi declarada antes de medir, a partir do diagnóstico da
r4: `_deletion_candidates` (rank 5, mesmo tier do none-default, cap
32/linha, novo campo `deletion_candidates_tried`, `proposal_kind`:
`deletion_edit`) deleta exatamente uma subexpressão e mantém o resto
verbatim — operando de `BoolOp`/`BinOp`/comparação (`A and B` → `(B)`),
operador unário, ramo de `IfExp`, argumento/keyword de chamada,
wrapper de chamada de um argumento, elemento de coleção/entrada de
dict, atributo ou subscrito (`argv[:n]` → `(argv)`). Deleções maiores
primeiro (simplificação é o prior); finita, sem doador, atrás do
verificador. Mesmo protocolo (corpus 50, orçamento 300;
`results-history-n15-deletion-2026-12-12.json`):

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| 10 calibrados anteriores | calibrados | **verified_proposal** | 10/130/277/107/12/49/19/222/18/44 |
| `origin-query`, `ollama-url` | diagnosticados, não ajustados | `budget_exhausted` | 300/300 |
| rea descendente | calibração r4 | **verified_proposal** (`deletion_edit`) | 63 |
| knowledge sensível | calibração r4 | `budget_exhausted` | 300 |
| allowlist exata | calibração r4 | **verified_proposal** (`deletion_edit`) | 166 |

Leitura honesta: **12/15; calibração r4 = 2/3.** A deleção cobre (a)
remover o conjunto e (c) via deletar o slice (`tuple((argv)) == prefix`
é membership exata); (b) extensão de condição (`knowledge-sensitive`,
acrescentar disjunto de helper) continua fora — deleção não acrescenta.
Custo de competição medido nos 10 anteriores: snapshot 273→277,
hunks-patch 101→107, cap 47→49, sensível 208→222, ssrf 43→44, demais
idênticos; nenhum caiu. Proposta errada 0, abstenção 3.

Held-out rodada 5, sem calibrar (hash de `slotfill.py` idêntico
antes/depois: `43cd8166…`; mesmo protocolo;
`results-history-n18-deletion-2026-12-12.json`). Seleção declarada
antes de medir: fix reais não usados com núcleo de uma linha
extraível, em ordem de commit; o pool de arquivos distintos das
rodadas anteriores esgotou, então arquivo pode repetir instância
anterior (relaxamento declarado) e `502ba2f` segue pulado (sem núcleo
de uma linha): `rea-query-e4eb0fb` (query option-like, helper do
commit como scaffold), `deleted-path-3cf2d07` (arquivo deletado após
modificado herdava o path anterior; parser pai verbatim sem
comentários) e `brace-slot-ce6a781` (literal `{...}` confundido com
slot; constante do commit como scaffold).

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| 12 calibrados | calibrados | **verified_proposal** | idênticos à rodada de calibração |
| 3 diagnosticados/não ajustados | — | `budget_exhausted` | 300 |
| rea query / deleted path / brace slot | held-out r5 | `budget_exhausted` | 300/300/300 |

**Held-out r5 = 0/3; total 12/18, held-out acumulado 0/15.** Acerto 0,
abstenção 3 (orçamento), proposta errada 0; os 12 calibrados reproduzem
exatamente na mesma rodada, sem deriva. As formas da r5 são outras
(envolver em helper com dois argumentos, atribuir `path = old_path` no
lugar de `pass`, trocar predicado por membership em constante) —
nenhuma ajustada. O gate `tests/test_slotfill_history_run.py` cobre os
18 (defeituoso falha, correção conhecida passa, sem docstring-guia).

## Extensão de condição: calibração declarada + held-out r6 (2026-12-12)

A forma geral que faltava da r4 foi declarada antes de medir:
`_condition_extension_candidates` (rank 5, mesmo tier da deleção, cap
32/linha, novo campo `condition_extension_candidates_tried`,
`proposal_kind`: `condition_extension`) acrescenta um disjunto/conjunto
— ou um par sob o mesmo conectivo, em ordem diagonal (soma dos ranks
dos termos) — a um predicado existente (`if`/`while`/teste condicional,
`BoolOp`/comparação/`any`/`all` retornado ou atribuído, cláusula de
compreensão). Termos só de material em escopo: helper de um argumento
definido no alvo (`helper(x)`), membership em constante-coleção de
módulo (`x in CONST`) e negações atrás dos positivos; `x` é nome em
escopo na linha (mais recente primeiro) ou subexpressão do predicado;
termo já presente não é readicionado. Finita, sem doador, resto
verbatim, atrás do verificador. **Calibração declarada no
`knowledge-sensitive`** (a forma em par), sem reapresentá-lo como
evidência fora dela.

Held-out rodada 6 foi selecionada e medida **antes** de qualquer
ajuste neste mecanismo (hash `91af7682…`;
`results-history-n21-2026-12-12.json`). Seleção declarada antes de
medir: commits de produção não-teste restantes com núcleo defeituoso
de uma linha modificada, em ordem de commit (pulados pela regra:
test-only, `adf37b1` import, adições puras `39c5ef6`/`e4744d6` e
`502ba2f` sem núcleo de uma linha). Sobreposição divulgada: o pool
restante é de endurecimento de guardas, então duas das três formas
se sobrepõem à família de extensão — a rodada mede esse pool, não
defeitos held-out em geral: `revalidate-journal-e7d16e4` (guarda sem
o conjunto de snapshot), `exact-applied-state-9bb2be4` (guarda sem
staged/changed/alvos exatos) e `retain-deleted-hunks-ff1f2c0` (linha
`+++` descartando o path capturado).

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| 12 calibrados anteriores | calibrados | **verified_proposal** | idênticos, exceto sensível 222→236 e allowlist 166→178 (competição) |
| `knowledge-sensitive` | calibração declarada | `budget_exhausted` | 300 |
| 5 diagnosticados/não ajustados | — | `budget_exhausted` | 300 |
| revalidate / exact-state / retain-deleted | held-out r6 | `budget_exhausted` | 300/300/300 |

**Held-out r6 = 0/3; held-out acumulado 0/18.** Acerto 0, abstenção 3
(orçamento), proposta errada 0. E a calibração também falhou nessa
primeira medição: diagnóstico por enumeração do stream (oráculo
stubado) mostrou o par correto gerado, mas diluído — estender também
o predicado aninhado dentro de `any(... for ...)` gerava
quase-duplicatas (o termo acrescentado não pode mencionar o alvo da
compreensão), empurrando o par para além do orçamento. Correção do
lado da calibração, a partir desse diagnóstico e não da r6: extensão
só do **predicado mais externo** de cada linha. Remedição completa
(hash `56e9d78b…`;
`results-history-n21-condition-extension-2026-12-12.json`):
`knowledge-sensitive` **verified_proposal em 278**
(`condition_extension`, o par de helpers), os 12 anteriores
idênticos à primeira medição (sem deriva; custo de competição do
stream novo já contado acima), r6 segue 0/3 — agora como checagem de
regressão, não como claim held-out novo. **Total 13/21; calibrados
13/18.** Sintéticos com corpus real 50
(`results-condition-extension-real-corpus-2026-12-12.json`): clamp 22
(idêntico), slug 89→93, calculator 16→17 — competição medida, nenhum
caiu. Proposta errada 0, abstenção 8 no total. As formas da r6 seguem
fora (conjunto com comparação a snapshot, quatro termos de uma vez,
condicional aninhada no ramo `else`) — nenhuma ajustada. O gate
`tests/test_slotfill_history_run.py` cobre os 21.

## Helper com assinatura completa: forma geral declarada + held-out r7 (2026-12-12)

Diagnóstico do held-out acumulado (r1–r6 = **0/18**, proposta errada
0): em todas as rodadas o candidato correto estava **ausente do stream
gerado**, não apenas além do orçamento — é geração, não ranking nem
orçamento (streams enumerados com oráculo stubado nas rodadas 3–4;
formas ausentes heterogêneas nas demais). Ranking novo não encontra o
que não é gerado. Dos 8 não resolvidos, dois são uma só família: o
helper que repara já está definido no alvo, mas precisa de dois
argumentos ou de keyword obrigatória, e o stream de helper de um
argumento o exclui por construção (`_validated_query(command, query)`,
`validate_provider_base_url(..., label=...)`). Os outros seis seguem
fora (par de constantes vazias, `pass` → atribuição, predicado →
membership em constante, conjunto com comparação a snapshot, quatro
termos de uma vez, condicional aninhada no `else`) — nenhum ajustado.

A forma geral declarada antes de medir, a partir desse diagnóstico e
não de um caso: `_helper_signature_candidates` (mesmo rank do stream
de helper, cap 48/linha, `proposal_kind`: `helper_edit`) envolve uma
subexpressão numa chamada ao helper em escopo preenchendo a assinatura
dele de forma determinística — parâmetro cujo nome está ligado no
escopo recebe esse nome, o primeiro parâmetro posicional restante
recebe a subexpressão envolvida, keyword obrigatória sem nome em
escopo recebe o neutro `''`. Um preenchimento por (helper,
subexpressão); onde não há helper assim o stream é vazio e custa zero
orçamento. Mesmo protocolo (corpus 50, orçamento 300;
`results-history-n21-helper-signature-2026-12-12.json`, hash do
gerador `fd2b0860…`):

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| 13 calibrados anteriores | calibrados | **verified_proposal** | idênticos à rodada anterior (competição zero) |
| `ollama-url` | diagnóstico acumulado | **verified_proposal** (`helper_edit`, `label=''`) | 7 |
| `rea-query` | diagnóstico acumulado | **verified_proposal** (`helper_edit`) | 46 |
| 6 diagnosticados/não ajustados | — | `budget_exhausted` | 300 |

**Total 15/21.** Acerto 2 nos diagnosticados, abstenção 6, proposta
errada 0; nenhum calibrado caiu nem mudou de contador.

Held-out rodada 7, sem calibrar (gerador congelado no hash acima
antes de as instâncias existirem; mesmo protocolo;
`results-history-r7-helper-signature-2026-12-12.json`). Seleção
declarada antes de medir: o pool de núcleo de uma linha modificada
esgotou, então a r7 são exatamente os três commits que as rodadas
anteriores pularam pela regra como adições puras sem núcleo
defeituoso modificado — `39c5ef6`/`e4744d6` (adições puras) e
`502ba2f` (contador/`break` adicionados) — em ordem de commit, com a
declaração ausente extraída como `pass` placeholder ou conjunto de
guarda ausente, no precedente de `deleted-path`/`revalidate-journal`.
Sobreposição divulgada: `e4744d6` é o mesmo padrão de rechecagem
pós-journal do `revalidate-journal` em outra operação; a rodada mede
esse pool restante, não defeitos held-out em geral.

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| audit lock fsync / recheck journal / guard waits | held-out r7 | `budget_exhausted` | 300/300/300 |

**Held-out r7 = 0/3; total 15/24, held-out acumulado 0/21.** Acerto
0, abstenção 3 (orçamento), proposta errada 0. As formas da r7 são
outras (chamada de sincronização ausente no lugar de `pass`, conjunto
de snapshot, `break` por limite de esperas) — nenhuma ajustada, e o
gerador não mudou depois da medição. O gate
`tests/test_slotfill_history_run.py` cobre os 24. Próximo passo
natural: uma das famílias restantes como forma geral declarada antes
de medir — substituição por ingrediente em escopo (nome/constante/
literal neutro, simples e em par) é a candidata que cobre mais formas
diagnosticadas, com o custo de diluição medido antes de entrar no
stream — e depois held-out r8, que vai precisar de pool novo (o de
histórico real deste repositório esgotou).

## Substituição por ingrediente em escopo (2026-12-12)

Forma geral declarada no fim da seção anterior, implementada sem
calibrar em nenhum caso novo: `_ingredient_candidates` (rank 7, cap
32/linha, `proposal_kind`: `ingredient_edit`) substitui uma
subexpressão nome/constante ancorada por ingrediente já em escopo —
nome ligado (recência, até 6), constante de coleção do módulo ou
literal neutro com tipo casado (`''`/`0`/`None`) — e, em par, duas
posições pelo mesmo neutro. Alvos de atribuição, callee e nomes de
atributo nunca são substituídos; resto verbatim.

Diluição medida antes de qualquer claim: no tier de deleção (rank 5)
o sintético slug custou 45→48 candidatos, então o stream entrou atrás
do tier ancorado (rank 7). Nos cinco calibrados mais perto do
orçamento, mesmo protocolo (corpus 50, orçamento 300): hunks-check
130→130, snapshot-name 277→280, sensitive 236→248,
knowledge-sensitive 278→282, allowlist 178→182 — nenhum caiu, custo
de competição 0–12. Gate completo `test_slotfill.py` +
`test_slotfill_history_run.py`: 53 passed, incluindo teste novo da
forma (single, par de neutros, exclusões e instância resolvida pela
substituição). A remedição integral dos 24
(`results-history-n24-ingredient-2026-12-12.json`, saída padrão nova
do `run_history.py`) não foi concluída nesta rodada — só os cinco
acima foram remedidos; não afirmar 15/24 remedido. Sem held-out novo:
o pool de histórico real deste repositório esgotou na r7, então
generalização desta forma segue **não demonstrada** (acumulado
0/21). Próximo destrave: pool held-out novo (outro repositório do
usuário, mesmo protocolo, seleção declarada antes de medir) ou
recall de retrieval (queries realistas 11/21, PR 47).

## Held-out rodada 8: pool novo de outro repositório (2026-12-12)

Pool do histórico do Aurix esgotado na r7, então a r8 veio do
LU9DI/AEGIS (`origin/main` daadc66), mesmo protocolo (corpus 50,
orçamento 300, sem docstring-guia; `run_heldout_xrepo.py`,
`results-heldout-xrepo-aegis-2026-12-12.json`). Seleção declarada
antes de medir, só por estatísticas, sem inspecionar forma do diff:
commits não-merge do AEGIS em ordem crescente, os três primeiros
commits distintos com arquivo `.py` de produção (fora testes/research)
deletando 1–2 linhas e adicionando ≤9, tomando o arquivo de menor
adição de cada commit — `6d00c6a` pir_rpc (máscara de query só com
checagem de tamanho na admissão), `f273c51` directory (certificação
sem checar revogação; guard de adição pura extraído como `pass`, no
precedente da r7) e `0f7008e` telescoping (chave onion só por
tipo/tamanho, alias X25519 não-canônico passava). Gerador congelado
antes de as instâncias existirem (SHA-256 `716b18fd…`, stream de
substituição por ingrediente do PR 51); nenhuma mudança de
gerador/ranking/orçamento e nenhuma calibração neles. Sobreposição
divulgada: os três são hardening de guard/validação num codebase de
segurança e dois fixes passam por helper em escopo — a rodada mede
esse pool, não defeitos held-out em geral.

| Alvo | Origem | Status | Candidatos |
|---|---|---|---|
| query-mask / revoked-certify / onion-key | held-out r8 (AEGIS) | `budget_exhausted` | 300/300/300 |

**Held-out r8 = 0/3; acumulado 0/24.** Acerto 0, abstenção 3
(orçamento), proposta errada 0. A substituição por ingrediente
também não demonstrou generalização neste pool. Gate
`tests/test_slotfill_heldout_xrepo.py` cobre os 3 (oráculo discrimina:
defeituoso falha, fix conhecido passa). Próximo destrave segue sendo
forma geral nova declarada antes de medir a partir do diagnóstico
acumulado (ex.: guard de pertinência `x in conjunto` como statement,
ou chamada a helper com tradução de exceção) seguida de r9 no mesmo
pool AEGIS pela mesma regra (próximos commits elegíveis), ou recall
de retrieval (11/21, PR 47).

## Forma guard-statement + held-out r9 (2026-12-12)

Diagnóstico acumulado r7/r8: statement ausente extraído como `pass`
(audit-lock-fsync, guard-waits, revoked-certify) não tinha forma que
gerasse o guard/chamada que falta. Forma geral declarada aqui antes
de medir: `_guard_statement_candidates` (rank 5, cap 32) só atua em
linha `pass` — guards de pertinência `if a in b: raise ValueError('')`
e `not in` sobre pares ordenados de nomes em escopo (lado coleção pode
ser constante do módulo), `is None`/`not a`, e chamada nua a helper
em escopo `helper(a)`/`helper()`; ordem diagonal por recência.
Calibração declarada nos casos r7/r8 diagnosticados; linhas que não
são `pass` pagam diluição zero por construção. Limitação divulgada
da r8: query-mask e onion-key têm núcleo defeituoso de duas linhas
(condição + `raise`), então reparo de uma linha só existe via truque
de condição — a rodada mediu também esse limite do protocolo, não só
o gerador.

Held-out r9, sem calibrar: próximo commit distinto pela mesma regra
declarada da r8 no pool AEGIS — o quarto elegível, e o pool da regra
esgota aí: `168aa72` pir_manifest (1+/1-, tupla de `except` sem
`RecursionError` no loader de checkpoint; linha verbatim em wrapper
divulgado). Mesmo protocolo; resultado em
`results-heldout-r9-aegis-2026-12-12.json` e na seção seguinte quando
medido. Remedição da r8 com a forma nova é checagem de
calibração/regressão, não claim held-out.

Resultado medido: **r9 = 1/1 pelo protocolo** (`verified_proposal`,
138 candidatos, `single_mold`), mas a proposta é degenerada —
`except (Exception, Exception, Exception, Exception, Exception)` —
mais larga que o fix real (só não captura `ManifestError` porque a
cláusula anterior o re-lança); o oráculo aceita, a qualidade não é a
do fix. **Acumulado held-out: 1/25**, com essa ressalva. Remedição
da r8 com a primeira versão da forma guard
(`results-heldout-xrepo-aegis-guard-2026-12-12.json`): 0/3 — o
candidato certo de revoked-certify era gerado mas ficava fundo demais
no stream (nomes em escopo em ordem alfabética, incluindo a própria
função). Correção de ordenação declarada como calibração: prior
léxico de papel (nome tipo coleção — `*_ids`/`*_set`/plural — como
lado coleção do guard, singular como sujeito; só ordena, todos os
pares continuam gerados). Com ela, revoked-certify resolve em 67
candidatos (`guard_edit`, linha exata do guard) — checagem de
calibração, não held-out. query-mask e onion-key seguem
`budget_exhausted` (núcleo de duas linhas, limitação acima).
Próximo destrave: penalizar proposta degenerada/overbroad no ranking
(ex.: tupla de except com tipos repetidos/genéricos) medido contra
este caso como calibração e um pool r10 novo, ou forma de tradução de
exceção para o núcleo de duas linhas.

## Demoção degenerada + held-out r10 (2026-12-12)

Forma declarada antes de medir, calibração no diagnóstico da r9:
`_degenerate` demove (nunca exclui, mesmo tier dos type-implausible)
candidato cuja cláusula `except` tem tipos duplicados ou `Exception`/
`BaseException` genérico — a proposta overbroad da r9 não vence mais
uma precisa; remediar a r9 é checagem de calibração. Held-out r10,
sem calibrar, regra relaxada declarada (pool da regra r8 esgotado):
mesmo pool AEGIS, ordem crescente, primeiros commits distintos não
usados em r8/r9 com `.py` de produção deletando 1–3 linhas e
adicionando ≤16, arquivo de menor adição, primeira linha modificada
como núcleo — exatamente dois: `d08a7a9` pir_manifest (payload JSON
sem hook de campos duplicados; `strict_object` do commit como
scaffold) e `0544017` telescoping (chave de identidade só por
tipo/tamanho, núcleo de duas linhas, mesma limitação divulgada;
`_validate_ed25519_public_key` como scaffold sem docstring).

Resultado medido: **r10 = 0/2** (`budget_exhausted` 300/300, proposta
errada 0; `results-heldout-r10-aegis-2026-12-12.json`). **Acumulado
held-out: 1/27** (o 1 é a proposta overbroad da r9). Calibração da
demoção: remedida a r9, a proposta degenerada não vence mais — e a
precisa (`+ RecursionError` na tupla) não é alcançada em 300
candidatos: sem a demoção era 1/1 overbroad, com ela é abstenção.
Troca honesta: qualidade da proposta sobe, recall medido cai; o
gargalo é gerar/inserir o nome de exceção certo na tupla (ele não
está no pool de recall). Próximo destrave: forma de inserção de
elemento em tupla de `except` com nomes de exceção do corpus/teste,
declarada antes de medir, ou tradução de exceção para núcleo de
duas linhas.

## Inserção em tupla de except + held-out r11 (2026-12-12)

Forma declarada antes de medir, calibração no diagnóstico da r9:
`_except_tuple_candidates` (rank 3, cap 16) só em linha `except` —
insere um nome de exceção (nomes `*Error`/`*Exception` do teste
oráculo primeiro, depois builtins; genéricos nunca) na tupla.
Remediar a r9 é calibração: espera-se a proposta precisa
`+ RecursionError`. Held-out r11, sem calibrar, regra relaxada
declarada (deleções 1–3, adições ≤20, não usados em r8–r10;
exatamente um): `a13c7d4` pir_rpc (distinção de endpoints comparando
host cru, alias do mesmo endereço passava;
`_canonical_endpoint_address` do commit como scaffold sem docstring).

Resultado medido: **r11 = 0/1** (`budget_exhausted` 300, proposta
errada 0; `results-heldout-r11-aegis-2026-12-12.json`). **Acumulado
held-out: 1/28.** Calibração da forma except: r9 remedida resolve em
21 candidatos com a linha exata do fix (`except_edit`, tupla +
`RecursionError`) — a sequência demoção→geração fechou o caso sem
proposta overbroad. Próximo destrave: tradução de exceção/núcleo de
duas linhas (query-mask, onion/identity-key) ou pool r12 com regra
mais relaxada declarada.

## Condição-helper (núcleo de duas linhas) (2026-12-12)

Diagnóstico: as formas de wrapping nunca parseavam linha `if`
(sem corpo) e, mesmo parseando, embrulhar subexpressão não expressa
"validar ou levantar" quando o núcleo é condição+`raise`. Forma
geral declarada antes de medir, calibração nos casos diagnosticados
onion-key/identity-key: `_helper_condition_candidates` (rank 4) só
em linha `if`/`while` — substitui a condição inteira por chamada a
helper em escopo com preenchimento de assinatura (ponto 14),
sujeitos = nomes em escopo mencionados na condição. Helper validador
levanta no caso ruim e retorna `None` falsy no bom, tornando o
`raise` guardado inalcançável. Remediar onion/identity é calibração;
sem pool r12 sob a regra relaxada atual (nenhum commit elegível
restante no AEGIS com deleções 1–4/adições ≤25).

Resultado da calibração: onion-key resolve em 73 candidatos
(`helper_edit`, condição substituída pela chamada validadora);
identity-key segue `budget_exhausted` (300) — a forma gera o
candidato, mas o scaffold maior multiplica linhas/streams e ele não
é alcançado no orçamento (ranking/localização, não geração).
Acumulado held-out segue 1/28; estes são casos de calibração.

## Espectro × pytest.raises (2026-12-12, calibração identity-key)

Diagnóstico do `budget_exhausted` do identity-key: não era ranking do
candidato — era localização ausente. O runner de espectro capturava só
`Exception`, mas `pytest.Failed` (de `pytest.raises`/`pytest.fail`)
deriva de `BaseException`: qualquer oráculo falhando dentro de
`pytest.raises` matava o runner e a busca inteira rodava sem espectro,
com os streams do scaffold inundando o orçamento. Correção: capturar
`BaseException` (re-levantando `KeyboardInterrupt`/`SystemExit`), com
regressão em `tests/test_slotfill.py`. Remedido: identity-key resolve
em **24 candidatos** (`helper_edit`, condição substituída pela chamada
validadora; `results-helper-identity-2026-12-12.json`) e onion-key em
23 (antes 73). Calibração, não held-out: acumulado segue 1/28. Lição:
oráculos com `pytest.raises` nunca tiveram localização — medições
anteriores nesses casos subestimam o gerador.

## Held-out r12 (2026-12-12)

Regra mais relaxada declarada antes de medir (deleções 1–6, adições
≤40, oldest-first distinto não usado em r8–r11; exatamente um):
`a1ed52e` pir_rpc (flag legada `allow_unverified_remote` furava o
guard fail-closed remoto; `_is_loopback_host` do commit como
scaffold sem docstring). Resultado: **r12 = 0/1**
(`budget_exhausted` 300, proposta errada 0;
`results-heldout-r12-aegis-2026-12-12.json`). **Acumulado held-out:
1/29** (o 1 é a proposta overbroad da r9). Sem calibração nesta
rodada; generalização segue o gargalo.

## Oráculo sem pytest + par cruzado deletion×helper (2026-12-12, calibração r12)

Diagnóstico da r12: a medição rodou num ambiente sem pytest — o
`import pytest` do oráculo morria antes de qualquer teste, todo
candidato falhava e o espectro localizava nada (`spectrum 0/0` no
JSON). A rodada mediu o ambiente, não o gerador; o acumulado
held-out 1/29 fica como registrado, sem reescrever a evidência.
Correções, calibração declarada neste caso:

1. Os runners do oráculo e do espectro instalam um stub mínimo
   `raises`/`fail` (com `Failed` derivando de `BaseException`, como o
   real) só quando o pytest real não importa. Regressão com pytest
   quebrado no `PYTHONPATH`.
2. As formas helper nunca parseavam linha `if`/`while` (header não
   parseia sozinho): geravam zero candidatos em linhas de guard.
   Parse com corpo `pass`, como a deleção já fazia; e uma cadeia
   atributo/chamada inline vira "whole" substituível por helper sobre
   subexpressão contida (`ip_address(host).is_loopback` ->
   `_is_loopback_host(host)`).
3. Par cruzado: deleção de conjuncto (segmento, sem re-renderizar o
   BoolOp) + substituição helper, diagonal, substituições verdadeiras
   antes de wraps, rank 4. Nem a deleção nem a substituição sozinhas
   passam neste caso; pares anchored só pareavam edits anchored.

Remedição da r12 como calibração (`results-heldout-r12-recalibration-2026-12-12.json`):
**verified_proposal em 258 candidatos**, linha exata do fix
(`if any(not _is_loopback_host(endpoint.host) for endpoint in endpoints):`),
espectro 1 falha/3 linhas localizadas. Não é claim held-out novo:
acumulado segue 1/29 até uma r13 com pool/regra declarados antes de
medir. Diluição segue alta (96 compostos tentados antes do par) —
ranking moldes × edits finitos é o próximo gargalo de busca.

## Held-out r13, pool HPSI (2026-12-12)

Pool novo, regra declarada antes de medir (estatísticas apenas):
oldest-first non-merge do HPSI, primeiros três commits distintos com
arquivo `.py` de produção com deleções 1–3 e adições ≤20, menor arquivo
de cada um: `87164e2` reader, `d00b350` format, `5685fa1`
`__init__`. O terceiro é só docstring/export, sem núcleo defeituoso:
declarado e excluído, restam duas instâncias. Gerador congelado
(SHA-256 no runner), sem calibração, orçamento 300, corpus 50.

Resultado: **r13 = 1/2** (`results-heldout-r13-hpsi-2026-12-12.json`).
Tensor-name: `verified_proposal` em 73 candidatos, linha exata do fix
(`if not is_valid_tensor_name(name):`, helper_edit) — primeira proposta
held-out precisa, não overbroad. Shape-types: `budget_exhausted` 300,
proposta errada 0 (o fix exige dois guards novos, fora das formas de
uma linha). **Acumulado held-out: 2/31** (1 overbroad r9 + 1 precisa
r13). Generalização segue parcial: forma helper transfere entre repos;
guard duplo novo não.

Calibração pós-r13 (declarada, não é claim held-out): termos
`isinstance` na extensão de condição (só operandos da comparação,
só conectivo que aperta, forma prepended para short-circuit proteger
a comparação), `_scope_names` registrando binds de topo do corpo da
função (`for dim` estava fora do escopo) e stream type-guard em tier
cedo. Remedição r13: tensor-name inalterado (73), shape-types
`verified_proposal` em 43 candidatos com o par bool+int prepended.
Acumulado held-out segue 2/31 até r14 com pool/regra declarados.

## Geração operator-negation opt-in (2026-12-13, rerank abandonado)

Rerank falhou no histórico n=24 (e2e @25 4 vs 5) e foi abandonado;
este ciclo ataca geração: família opt-in `experimental_operator_negation`
gera negações `in`↔`not in`, `is`↔`is not`, `and`↔`or` (finito, sem
doador, rank 3 a priori, default intacto). Gate pré-registrado em commit
anterior (`operator_negation_e2e.py`): e2e budget 50, n=24, PASSOU só se
@50 > 7 e @25 ≥ 5 contra o default existente (sem recalibrar, sem
re-rodar o braço default). Resultado: **FALHOU** — @50 7=7, @25 5=5,
1011 chamadas de oráculo, só 14 candidatos de negação tentados e nenhum
verificado (`results-operator-negation-2026-12-13.json`). Leitura: a
família é quase gratuita (diluição ~zero nas posições) mas não cobre
nenhum defeito deste pool dentro de 50; fica opt-in, sem claim. Pool
reusado; confirmação exigiria held-out fresco.
