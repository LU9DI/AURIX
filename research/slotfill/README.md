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
| clamp | verified_proposal | 21 | `return high` |
| slug | verified_proposal | 17 | `return text.strip().lower().replace(' ', '-')` |
| calculator | verified_proposal | 6 | `return a + b` |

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
