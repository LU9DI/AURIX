# Corpus real consentido para promoção de retrieval — spec (sem promoção automática)

Estado verificado ao vivo em 2026-12-17 (main `9292352`, pós-#175):
as variantes de retrieval recentes são **opt-in, default inalterado,
nenhuma promovida** — MMR/diversidade (#169), proximidade (#170),
stopword rescue substitutivo (#171; gate shadow SQuAD NÃO atingido no
#173, 5 regressões), quorum fallback (#172) e stopword rescue
**aditivo** (#174; gate shadow AZTI-20 atingido na fatia reserva
`hash % 5 == 1` do SQuAD v1.1 dev, zero regressões). Os docs dessas
variantes repetem o mesmo gate final: **promoção a default exige
medição pré-registrada em corpus real consentido de Lucas + decisão
explícita dele**. Esta spec define esse corpus e esse protocolo.
Ela não coleta dado nenhum, não promove nada e não autoriza coleta:
autorizar a coleta é decisão separada de Lucas (seção 9).

Conjuntos gastos, proibidos para qualquer decisão de promoção
(nem como dev de tuning da variante medida): BEIR NFCorpus
(holdout 200 + reservadas 123), BEIR FiQA e ArguAna
(`docs/BEIR_FIQA_ARGUANA_HOLDOUT.md`), fatias SQuAD dev
`hash % 5 == 0` (#173) e `== 1` (#174) para as variantes de
stopword. As fatias SQuAD 2/3/4 seguem reserva pública; mesmo
passando nelas, nada promove sem este protocolo — corpus público
em inglês não é o uso real (PT, documentos do Lucas).

## 1. O que conta como "corpus real"

Pares (consulta real, documentos reais, julgamento de relevância)
do uso que o Aurix deve servir: buscas que Lucas de fato faria
sobre documentos que ele de fato indexaria. Não conta: fixture
sintética, consulta gerada por IA sem uso real correspondente,
benchmark público, nem documento de terceiro sem base de uso
registrada (seção 3). Uma variante por pré-registro: medir
#169/#170/#172/#174 em pacote ("tudo ligado") é proibido, porque
ganho/regressão não seria atribuível; a variante substitutiva do
#171 só volta a ser candidata se Lucas a reabrir explicitamente
(o #174 aditivo é o sucessor dela).

## 2. Tamanho mínimo (piso duro, não meta)

O gargalo estatístico não é o total de consultas, é o número de
consultas onde a variante **dispara** e onde o baseline **falha**.
Referência: no #174 o resgate disparou em 112/2.109 elegíveis
(5,3%). Com prevalência natural dessa ordem, held-out pequeno não
tem poder para distinguir ganho de ruído.

- Documentos indexados: **>= 5.000** documentos reais distintos
  (após dedupe), cobrindo as fontes que Lucas declarar em escopo;
  nenhuma fonte > 70% do corpus sem justificativa registrada.
- Consultas julgadas: **dev >= 300** e **held-out >= 600**
  (piso absoluto do held-out: 400, e só com justificativa de poder
  registrada no pré-registro).
- No held-out, para a variante medida: **>= 80 consultas onde ela
  dispara** e **>= 100 falhas do baseline** (Recall@10 = 0).
  Se a prevalência natural não entregar isso em 600 consultas,
  coleta-se mais consultas reais — **não** se enriquece o held-out
  com consultas fabricadas para disparar a variante. Enriquecimento
  (sobreamostrar consultas do tipo que dispara) só é permitido no
  dev; no held-out, no máximo estratificação pré-registrada com
  pesos declarados antes da medição e métricas reportadas com e
  sem peso.
- Cada consulta julgada tem **>= 1 documento relevante conhecido**
  (qrel grau >= 1) ou é marcada `no_relevant` explicitamente e
  contada fora do denominador de Recall (mas dentro do de
  regressão/vazio). Consulta sem julgamento não entra em métrica.
- Julgamento: escala 0/1/2 (irrelevante / útil / é o alvo),
  pooling cego (seção 6). Amostra de >= 20% com segundo julgador
  (ou re-julgamento cego do mesmo julgador após >= 7 dias);
  concordância reportada (kappa de Cohen); kappa < 0,6 pausa o
  protocolo para recalibrar a rubrica no dev — nunca no held-out.

Se o corpus real disponível for menor que o piso, a conclusão
honesta é "sem evidência para promover", não baixar o piso em
silêncio. Baixar piso exige emenda a esta spec, aprovada por Lucas
antes da coleta, com o cálculo de poder anexado.

## 3. Intake, consentimento e LGPD

Base: LGPD (Lei 13.709/2018). Isto é spec de engenharia, não
parecer jurídico; se entrar dado de terceiro em escala, Lucas
decide se busca revisão jurídica antes.

- **Finalidade única e declarada**: medir qualidade de retrieval
  do Aurix para decisão de promoção. Qualquer outro uso (treino de
  modelo, publicação, compartilhamento, envio a IA externa) exige
  consentimento novo e específico — o deste protocolo não cobre.
- **Base legal por fonte**, registrada no manifesto (seção 4):
  `consent_basis` ∈ {`owner` (documento/consulta do próprio
  Lucas), `explicit-consent` (terceiro consentiu para esta
  finalidade, com registro datado e revogável), `public-license`
  (licença pública identificada, com nome/versão), `contract`}
  — sem valor válido, o item não entra. Legítimo interesse não é
  presumido nesta spec.
- **Terceiros**: documento ou consulta que identifique terceiro
  (nome, e-mail, conversa, dado de cliente) só entra com
  `explicit-consent` dessa pessoa ou após anonimização que impeça
  reidentificação razoável — pseudonimizar (trocar nome por código
  reversível) não é anonimizar e continua sendo dado pessoal.
- **Dados sensíveis** (art. 5º, II: saúde, biometria, opinião
  política, religião, vida sexual etc.) e dados de menores:
  **excluídos por padrão**; inclusão exige decisão explícita de
  Lucas item a item, fora do fluxo em massa.
- **Minimização**: coletar só título/corpo necessários à busca e
  à consulta; sem metadado supérfluo (geolocalização, ids de
  dispositivo, histórico além da consulta). Segredos (tokens,
  senhas, chaves) são removidos no intake por varredura automática
  + conferência amostral; achado de segredo aborta o lote até
  limpeza e rotação ser avaliada por Lucas.
- **Local-first, sem egress**: corpus bruto e qrels ficam só na
  máquina/armazenamento que Lucas designar, cifrados em repouso,
  acesso restrito a quem ele nomear. **Nunca** commitar corpus,
  consultas ou qrels neste repositório público — no repo entram só
  manifesto agregado, hashes (SHA-256) e resultados agregados.
  Nenhum envio a API/IA externa durante intake, julgamento ou
  medição sem decisão explícita separada.
- **Retenção e revogação**: prazo de retenção declarado no
  manifesto (sugestão: apagar o bruto <= 90 dias após a decisão de
  promoção, mantendo hashes e agregados); revogação de
  consentimento remove o item do corpus e de qualquer medição
  futura, e é registrada (sem republicar o conteúdo removido).
  Direitos do titular (acesso, correção, eliminação — art. 18)
  têm canal nomeado por Lucas no manifesto.
- **Registro de tratamento**: o manifesto da seção 4 é o registro
  mínimo (fontes, bases, finalidade, retenção, responsáveis).
  Incidente (vazamento, acesso indevido) pausa o protocolo e é
  reportado a Lucas antes de qualquer medição.

## 4. Manifesto de intake (por lote, antes de indexar)

Arquivo local (fora do repo) + resumo agregado commitável:

```json
{
  "corpus_id": "aurix-real-AAAA-MM",
  "purpose": "retrieval promotion measurement only",
  "controller": "<quem decide, nomeado por Lucas>",
  "retention_days_after_decision": 90,
  "sources": [
    {"source": "<nome da fonte>", "consent_basis": "owner",
     "items": 0, "collected_at": "AAAA-MM-DD",
     "license_or_consent_ref": "<ref local, sem dado pessoal>"}
  ],
  "exclusions": ["sensitive", "minors", "secrets", "third-party-no-consent"],
  "sha256_docs": "<hash do arquivo de documentos>",
  "sha256_queries": "<hash do arquivo de consultas>",
  "sha256_qrels_sealed": "<hash dos qrels do held-out, selados>"
}
```

Intake rejeita lote se: hash não confere, item sem
`consent_basis`, duplicata exata (mesmo hash de conteúdo) não
declarada, ou varredura de segredo/PII sinalizar sem resolução
registrada. Rejeição é registrada com motivo; nada entra "no
jeito" para completar tamanho.

## 5. Split dev / held-out

- Split **antes** de qualquer medição e de qualquer olhar em
  resultado por consulta: dev 40% / held-out 60% das consultas
  julgadas (respeitados os pisos da seção 2).
- Unidade de split é o **cluster**, não a consulta solta:
  consultas quase-duplicadas (Jaccard de tokens >= 0,8 ou mesma
  intenção declarada) e documentos quase-duplicados caem do mesmo
  lado. Se houver carimbo de tempo confiável, preferir corte
  temporal (held-out = consultas mais recentes) com a data do
  corte no pré-registro; senão, hash determinístico
  `sha256("aurix-real-corpus-v1:<query_id>")` com regra publicada
  no pré-registro, cega a resultados.
- O índice de documentos é o mesmo para dev e held-out (é o corpus
  real); o que se separa é consulta+qrel. Documento que só existe
  porque uma consulta do held-out o citou (vazamento consulta→doc)
  é proibido: documento entra por fonte declarada, não por qrel.
- Dev pode ser inspecionado, usado para calibrar rubrica, corrigir
  bug de harness e escolher **uma** variante candidata. Held-out
  não é inspecionado por consulta antes da execução única;
  depois dela está **gasto** para aquela variante (como NFCorpus/
  FiQA/ArguAna/SQuAD 0/1): sem tuning, sem re-execução para
  "preencher métrica", resultado negativo publicado igual.

## 6. Anti-vazamento

1. **Pré-registro mergeado antes** de destravar o held-out:
   variante + commit exato, configuração congelada (parâmetros,
   limites), métrica primária, gates da seção 7, regra de split,
   hashes do manifesto. O hash do doc de pré-registro é citado no
   relatório de resultado.
2. **Qrels selados**: julgamentos do held-out ficam cifrados/
   fora do alcance de quem roda a variante até a execução;
   pooling para julgamento mistura baseline+variante embaralhados
   e cegos quanto ao braço, julgados antes de qualquer métrica.
3. **Braços explícitos**: baseline = default ativo chamado
   explicitamente; variante = opt-in explícito; default conferido
   idêntico antes/depois em 100% das consultas (como #173/#174).
4. **Execução única** do held-out por variante; falha de harness
   no meio só permite re-execução se nenhum resultado parcial foi
   visto, com o incidente registrado — viu número, gastou.
5. **Sem contaminação cruzada**: nada aprendido no held-out
   (termo, stopword, limiar) volta para código/config; correção
   motivada pelo held-out exige corpus novo ou fatia reserva nova
   pré-registrada. Consultas do held-out não viram fixture de CI
   (fixture sintética equivalente, sem dado real, pode).
6. **Log de acesso** ao corpus bruto e aos qrels (quem, quando,
   para quê), revisado no relatório final.

## 7. Métricas e gates pré-registrados

Métrica primária depende do tipo da variante, escolhida no
pré-registro (uma só; as demais são secundárias reportadas):

- Variantes de resgate/fallback (#172 quorum, #174 stopword
  aditivo): primária = **Recall@10 nas falhas do baseline**.
- Variantes de rerank (#169 MMR, #170 proximidade): primária =
  **nDCG@10 geral** (qrels 0/1/2).

Gate de evidência (todos exigidos; falhar qualquer um = evidência
negativa registrada, sem promoção e sem re-tentar neste held-out):

1. Disparo e falhas mínimos da seção 2 atingidos no held-out.
2. Delta da primária >= **+0,02** absoluto vs baseline pareado.
3. IC95 do delta (bootstrap pareado, 10.000 reamostragens, seed
   fixada no pré-registro) com limite inferior **> 0**.
4. Sign test pareado unilateral **p < 0,01**.
5. Regressões: consultas passantes do baseline que a variante
   derruba (Recall@10 1→0) <= **0,5% das passantes** e, para
   resgate aditivo, meta declarada de **zero** (qualquer regressão
   exige justificativa explícita de Lucas para ainda considerar
   promoção — o padrão do #173 foi reprovar com 5).
6. Consultas onde a variante não dispara: resultado idêntico ao
   baseline em **100%**; default idêntico antes/depois em 100%.
7. Taxa de resultado vazio não aumenta; latência p95 <= baseline
   +20% e < 80 ms/consulta no hardware declarado.
8. Subgrupos pré-declarados (por fonte e por idioma, se houver
   mais de um) reportados; nenhum subgrupo com >= 50 consultas
   pode ter delta da primária < **-0,02** sem reprovar o gate.

Reporte obrigatório, passe ou falhe: N por braço, disparos,
falhas/passantes, deltas com IC, wins/losses/ties, vazios,
latência mediana/p95, kappa do julgamento, hashes e commit.
Número sem denominador não é evidência.

## 8. Decisão de promoção (nunca automática)

Passar no gate da seção 7 produz **recomendação**, não promoção.
Promoção exige, nesta ordem: (a) relatório completo publicado no
repo (agregados, sem dado real); (b) decisão explícita registrada
de Lucas nomeando a variante; (c) PR separado que muda o default,
com teste de regressão e caminho de rollback (voltar ao opt-in)
descrito; (d) observação pós-promoção no dev (nunca reabrindo o
held-out gasto) por período que Lucas definir. Silêncio, gate
verde ou merge desta spec não são decisão de promoção.

## 9. O que Lucas precisa fornecer / decidir

Fornecer (sem isso o protocolo não começa):

1. Fontes reais em escopo (quais documentos/consultas são o uso
   real) e acesso local a elas — coleta é local, nada é enviado
   para fora por esta spec.
2. Consultas reais ou autorização para extraí-las de histórico
   local dele, com o período declarado.
3. Tempo de julgamento: quem julga relevância (ele ou delegado
   nomeado) — estimativa: pooling de ~600 consultas held-out +
   300 dev, top-10 por braço, é o maior custo humano do protocolo.
4. Local de armazenamento cifrado e quem tem acesso.

Decidir (registrado no manifesto/pré-registro):

5. Bases de consentimento por fonte e exclusões (seção 3),
   incluindo se algum dado de terceiro entra e com que registro.
6. Prazo de retenção e destino do bruto após a decisão.
7. Qual variante medir primeiro (sugestão técnica, não decisão:
   #174 aditivo, por já ter gate shadow atingido fora do
   sintético) — uma por vez.
8. Se aceita os pisos da seção 2 e os limiares da seção 7 ou
   emenda antes da coleta (depois da coleta, limiar não muda).
9. Após o relatório: promover ou não, variante nomeada (seção 8).

## 10. Não-objetivos

Não treinar modelo com o corpus; não publicar corpus/qrels; não
reutilizar holdout gasto; não medir pacote de variantes; não
transformar esta spec em coleta — ela só define as regras para
quando Lucas mandar coletar.
