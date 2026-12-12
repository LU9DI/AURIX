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
