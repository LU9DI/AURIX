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
