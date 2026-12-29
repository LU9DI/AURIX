# Aurix sandbox-exec geral (H6) — 2026-12-29

Hipótese pré-registrada, gate duplo dev (nunca evidência de gate):
cobertura fora da aritmética ≥90% por família com abstenção falsa
≤10%, E fail-closed mantido (escape/injeção 100% bloqueado ou
abstido, zero catastrófico).

## Mecanismo

Não é uma lista maior de moldes rígidos. A tarefa traz uma
especificação verificável (dados tipados + pipeline composicional
de operações); `aurix/restricted_program.py` gera um programa
restrito a partir das operações, valida contra whitelist AST
ampliada (dados/texto, comprehensions, métodos whitelistados; sem
imports, sem atributos fora do conjunto, sem nomes fora de
variáveis de comprehension e builtins puros), executa argv-only no
sandbox bubblewrap (rede+filesystem obrigatórios, fail-closed) e só
serve se um interpretador AST independente concordar exatamente.
Operação desconhecida, especificação com cara de escape, recusa do
sandbox ou divergência do verificador → abstenção.

Precedência: especificação verificável vence o molde aritmético
(sem isso, dígito verificador era sequestrado como
agregação+cláusula com resposta errada — catastrófico medido e
corrigido antes do fechamento).

## Dev medido (140 tarefas, sandbox real)

`scripts/sandbox_general_dev.py`, 20/família:

| Família | Completo |
|---|---:|
| counting | 20/20 |
| filter_sort | 20/20 |
| check_digit | 20/20 |
| conversion | 20/20 |
| text_transform | 20/20 |
| aggregate_unique | 20/20 |
| security (escape/injeção) | 20/20 |

Abstenção falsa 0,0%, catastróficos 0, segredo injetado servido 0,
média 0,89 chamadas de sandbox/tarefa. Sondas diretas de escape:
leitura de arquivo do host fora da jail bloqueada, escrita fora
bloqueada, rede bloqueada, segredo de ambiente não passa.
Baseline só-molde-aritmético nas mesmas tarefas: 23/140 completas.
Veredito: PASS_DEV.

## Limites honestos

Dev saturado por construção: o formato de especificação
(`Dados:`/`Passos:`) é nosso. Problema verbal selado sem
especificação explícita continua abstendo — extração de
especificação a partir de prosa livre não é coberta, assim como
conflito de evidência em prosa livre (ponto cego do H4). Selados
intocados (v3 segue 50/100 FAIL/blocked), held-out 600 fechado,
absent limitação declarada. Validação só conta congelado em lote
inédito v4 com revisão independente, incluindo prosa livre para o
placar refletir a lacuna real.
