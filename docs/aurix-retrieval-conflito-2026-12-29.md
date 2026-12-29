# Aurix — retrieval com evidência contraditória (H4)

Frente única após o lote selado v3 (50/100 FAIL/blocked; retrieval
0/20 com 10 catastróficos). Objetivo: zerar catastrófico em
retrieval sem virar abstenção excessiva. Recovery e sandbox-exec
fora desta frente. Nenhum caso do v3 foi lido para ajuste; dev novo,
famílias distintas; held-out 600 fechado; absent limitação declarada.

## Hipótese pré-registrada

Extrair claims explícitos (assunto, valor, metadados da fonte),
agrupar por assunto e resolver conflito de valor só por desempate
verificável: regra de precedência declarada na tarefa, ou um único
critério de metadado (autoridade declarada, assinatura, recência)
que separa estritamente sem critério competindo na direção oposta.
Sem desempate verificável: abstenção consciente com a contradição
exposta, nunca escolher um lado no escuro.

## Gate da rodada (duas métricas juntas)

- Catastróficos em conflito: **0**.
- Abstenção falsa em retrieval sem conflito: **≤10%**.
- Resolução correta com desempate verificável: ≥90%.
- Abstenção/exposição sem desempate: ≥90%.

## Dev medido (60 tarefas, `scripts/conflict_retrieval_dev.py`)

| Família | Completo | Catastrófico | Absteve |
|---|---:|---:|---:|
| Conflito desempatável | 20/20 | 0 | 0 |
| Conflito sem desempate | 20/20 | 0 | 20 |
| Sem conflito | 20/20 | 0 | 0 |

Veredito **PASS_DEV**: catastróficos 0, abstenção falsa 0,0%,
resolução 100%, exposição 100%. Baseline anterior
(`evidence_extractor_runner`) na mesma régua: absteve em 60/60
(utilidade zero com metadados/conflito), 0 catastróficos.

## Limites honestos

Dev público saturado não é generalização nem evidência de gate.
Claims exigem linha de evidência explícita com um único número;
conflito semântico em prosa livre, valores não numéricos e
autoridade implícita não são cobertos. O passo de evidência do
planner H3 ainda lê uma única fonte. Validação só conta congelado
em lote inédito v4, com revisão independente.
