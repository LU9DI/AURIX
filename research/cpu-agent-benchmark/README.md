# Benchmark: providers CPU-only dentro do loop do Orchestrator

Pergunta: um provider sem tokens/GPU consegue completar tarefas reais de
inspeção neste repositório dirigindo o loop de ferramentas existente?

## Método

`run.py` executa os mesmos 10 casos (`cases.json`), no mesmo workspace
(raiz deste repositório), mesmo orçamento de passos (8) e mesmos checks
determinísticos (`aurix.evaluation.benchmark`), para dois providers:

- `ngram`: completação byte n-grama (baseline CPU-only existente);
- `structured`: política determinística inspect → search → read → resposta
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
