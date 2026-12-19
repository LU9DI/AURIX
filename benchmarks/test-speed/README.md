# Aurix — protocolo test-speed (otimização de tempo de testes)

Integrado ao repo em `benchmarks/test-speed/` (testes em
`tests/test_test_speed_protocol.py`), corpus 100% sintético/determinístico,
sem download, sem dado real. **Não promove nada, não afrouxa gate, fatia 4 e
default intactos.** Triagem nunca aprova gate; promoção segue bloqueada
sem corpus real consentido + qrels selados + LGPD.

## Desenho

### 1. Suíte em estágios, limiares pré-fixados
| Estágio | N | Roda quando | Limiares (pré-fixados) |
|---|---|---|---|
| smoke | 1k | sempre | recall@100 = 1,000; recall acento = 1,000; telemetria erros = 0; CPU p95 ≤ 25ms (teto do protótipo) |
| medium | 5k | smoke PASS_TRIAGE | idem |
| large | 20k | medium PASS_TRIAGE | idem |
| concurrency (proc4) | 20k | large PASS_TRIAGE | speedup pré-registrado + regra CPU/wall abaixo |

Vereditos possíveis: `PASS_TRIAGE` / `FAIL` / `INCONCLUSIVE_HOST` /
`INCONCLUSIVE_HOST_EXHAUSTED` (terminal, ver §2).
Não existe veredito "gate aprovado" nesta suíte (`gate_approved: false`
sempre no protótipo).

### 2. Parada cedo + teto anti-limbo (Lucas, 2026-12-19)
`FAIL` em qualquer estágio aborta os seguintes sem repetir: regressão de
recall/acento/telemetria aparece no smoke (1k) e não paga 5k/20k/concorrência.
`INCONCLUSIVE_HOST` repete **o mesmo estágio** até o teto pré-fixado
`MAX_INCONCLUSIVE_HOST_ATTEMPTS = 3` tentativas (chamador pode reduzir para
1–3, nunca elevar; fora disso, `ValueError`). Esgotado o teto, o veredito
vira **`INCONCLUSIVE_HOST_EXHAUSTED`**: estado terminal explícito, aborta os
estágios seguintes e sai com código **3** (fail visível no CI, distinguível
de `FAIL`=2 do código e de `PASS_TRIAGE`=0). Nunca limbo, nunca retry
infinito, nunca contado como pass/fail do código nas estatísticas do gate.
O relatório traz `attempts` (estágio/tentativa/veredito),
`inconclusive_host_attempts` e `max_inconclusive_host_attempts`.

### 3. Cache corpus+índice com invalidação por hash
Chave = SHA-256 de {schema, versão da dobra de acento, N, seed, nº
queries, relevantes/query, hash do vocabulário}. Arquivo guarda checksum
do corpo; mismatch/corrupção → reconstrói, nunca confia. Escrita atômica
(tmp + rename). Mudar dobra de acento, seed ou gerador invalida sozinho.
No repo real: cachear o arquivo SQLite/FTS5 pronto (snapshot .db) em vez
de JSON — ver medição abaixo.

### 4. CPU-time vs wall-time (não brigar com stall do host)
Cada estágio reporta `cpu_p95_ms`, `wall_p95_ms`, `stage_cpu_s`,
`stage_wall_s`, `cpu_wall_ratio` e `host_stall_est_s ≈ wall − cpu`
(1 processo). Regra pré-fixada:
- recall/acento/telemetria/CPU-p95 reprovam de verdade (`FAIL`);
- wall inflado com `cpu_wall_ratio < 0,70` → `INCONCLUSIVE_HOST`:
  latência não aprovada nem reprovada, repetir. Nunca aprovar por
  normalização.
- Concorrência: somar CPU de pai+filhos (`getrusage(RUSAGE_CHILDREN)`),
  normalizar `cpu/(wall×workers)`; speedup abaixo do limiar com
  normalizado < 0,70 → inconclusivo (caso do proc4 1,53× com stall de
  55–67ms: teria sido "repetir", não reprovação do código — e também
  não aprovação).

Reportar sempre os dois tempos lado a lado + ratio + veredito; número
de wall sozinho, sem ratio, não entra em relatório.

## Medição local real (método)
`python3 benchmarks/test-speed/benchmark.py --repeats 9` — mediana de 9 repetições no mesmo
processo, corpus sintético deste protótipo (não é o corpus do Aurix):

| Cenário | wall mediana | vs A |
|---|---|---|
| A completo 1k+5k+20k sem cache | 0,327s | 1,00× |
| B completo com cache quente (JSON) | 0,269s | 1,22× |
| C só smoke (cache quente) | 0,009s | 36× feedback* |
| D regressão injetada, parada cedo | 0,009s | 36× |
| E mesma regressão, rodando tudo (antigo) | 0,268s | — |

\* C não é trabalho equivalente: é tempo até primeiro sinal, sem
cobertura de 5k/20k. Comparação equivalente é D vs E: **mesmo veredito
FAIL em 0,009s vs 0,268s ≈ 30× mais rápido, −97% do tempo da run
reprovada** (neste protótipo).

Achado honesto: cache em JSON rende só 1,22× aqui porque desserializar
11MB custa quase o que regenerar o sintético custa. **Estimativa**
(não medido): no repo real, snapshot do .db FTS5 deve render mais,
porque poupa tokenização+inserção no índice de corpus maior; medir
antes de afirmar. Se render pouco, cache não vale a complexidade lá.

**Estimativa de economia no fluxo real** (rotulada, depende da fração
de runs reprovadas): run reprovada no smoke economiza ~todo o custo de
5k+20k+concorrência; run aprovada paga smoke+medium a mais (baratos,
cache quente) em troca de sinal em segundos. Economia líquida =
P(reprovar cedo) × custo dos estágios caros − custo smoke/medium.

## Riscos
- **Limbo de inconclusivo**: fechado pelo teto de 3 tentativas +
  `INCONCLUSIVE_HOST_EXHAUSTED` terminal com exit 3 (fail no CI).
- **Smoke verde ≠ correto em escala**: recall 1,000 em 1k não garante
  20k (por isso medium/large continuam obrigatórios p/ qualquer claim;
  smoke só acelera feedback e reprovação).
- **Cache velho silencioso**: mitigado por hash de params+versões e
  checksum; risco residual se alguém mudar o gerador sem subir
  `SCHEMA_VERSION`/`FOLD_VERSION` — incluir hash do código do gerador
  na chave ao portar p/ repo real.
- **CPU-time esconder latência real**: por isso CPU só decide
  FAIL/inconclusivo; aprovação de latência continua exigindo wall em
  host quieto (ratio ≥ 0,70).
- **Limiar 1,000 rígido**: correto p/ qrels sintéticos plantados;
  corpus real terá limiar próprio pré-registrado, não este.
- Cache em disco guarda corpus: com corpus real consentido, cache vira
  dado pessoal — LGPD/retenção antes de cachear qualquer coisa real.
  Aqui é só sintético.

## Como rodar
```bash
python3 benchmarks/test-speed/aurix_test_speed.py              # estágios c/ parada cedo
python3 benchmarks/test-speed/aurix_test_speed.py --smoke-only # só triagem
python3 benchmarks/test-speed/aurix_test_speed.py --inject-fault  # parada cedo
python3 benchmarks/test-speed/aurix_test_speed.py --max-inconclusive-attempts 1
python3 benchmarks/test-speed/benchmark.py --repeats 9
python3 -m pytest tests/test_test_speed_protocol.py -q
```

## Próximos passos (não feitos nesta integração)
1. Smoke 1k sintético no caminho padrão de dev; 5k/20k/concorrência só
   após smoke verde.
2. Cache do snapshot FTS5 por hash (params+versão dobra+hash gerador),
   medir ganho real antes de manter.
3. Relatório com CPU+wall+ratio sempre; `INCONCLUSIVE_HOST` repete até o
   teto de 3 e depois vira `INCONCLUSIVE_HOST_EXHAUSTED` (terminal),
   nunca contar como pass/fail nas estatísticas do gate.
