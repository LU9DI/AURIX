# Benchmark v4 — generalização (pré-registrado 2026-12-14, antes de medir/melhorar)
Motivo: held-out v3 4/6 abaixo do limiar >=5 (falhas categorias env-cache e
retired-status). NÃO abrir nem ajustar pelo cases-heldout.json.
Tarefas novas de desenvolvimento: cases-dev.json, 10 paráfrases PT com alvos
distintos (env cache TTL/capacidade, memória, modelo, busca, RAG, retired
PT x2, multihop PT, honestidade).
Limiares fixados ANTES de rodar: dev >=8/10; regressão nav 6/6, rea-v1 6/6,
rea-novo 8/8; honestidade passa; externas 0. Só após congelar o mecanismo
medir held-out uma vez, alvo >=5/6. Sem push (card expirado, aguardar
autorização), sem merge com check vermelho, sem claim de paridade.

## Resultado ciclo 1 (stub local, externas 0)
- Baseline dev 5/10 (falhas cache-ttl, cache-capacity, memory-backend,
  rag-limit, multihop-pt) — ABAIXO do limiar >=8.
- Mecanismo geral: mapa PT->vocabulario de codigo (segundos->ttl/seconds,
  itens->entries, memoria->memory/backend, provedor->provider...),
  intencao env ampliada (ajuste do ambiente), garantia de literal env/estado,
  idiom Provider: priorizado, split de clausula nao perde provedor.
- Final: dev 10/10, nav 6/6, rea-v1 6/6, rea-novo 8/8, externas 0.
- **NEGATIVO: held-out segue 4/6 (ho-env-cache, ho-retired-status),
  ABAIXO de >=5. Gate NAO passou.** Dev PT nao capturou a forma das
  parafrases held-out; nao ajustar nelas. Proximo ciclo: tarefas novas
  indiretas (sem "variavel/status/retired" explicitos).

## Ciclo 2 (pre-registrado antes de medir, apos negativo held-out 4/6)
Tarefas novas indiretas cases-dev2.json (10, EN/PT, sem "variavel/status/
retired" explicitos: toggle/lifetime de cache, withdrawn/superseded,
escolha de memoria, endpoint de busca, teto RAG, offline forcado).
Limiares: dev2 >=8/10; dev1 >=9/10; nav 6/6 rea-v1 6/6 rea-novo 8/8;
externas 0; held-out >=5/6 medido uma vez apos congelar. Sem ajustar no
held-out, sem push/merge.

## Resultado ciclo 2 (stub local, externas 0)
- Baseline dev2 3/10; intermediario 6/10 (lifetime + retired indireto).
- Mecanismo: intencao de configuracao indireta (how/como + dominio,
  configured/desligar), sinonimos withdrawn/deprecated/superseded->
  retired, intencao de status sem a palavra status.
- Final: dev2 10/10, dev1 10/10, nav 6/6, rea-v1 6/6, rea-novo 8/8.
- **NEGATIVO: held-out segue 4/6 (ho-env-cache, ho-retired-status),
  ABAIXO de >=5. Gate NAO passou.** Formas indiretas tambem nao eram a
  lacuna. Ciclo 3: outras formas (valor padrao numerico, abreviacao
  env, setting/knob, negacao, multihop cache+retired, verbo de mudanca
  em subordinada, return code).

## Ciclo 3 (pre-registrado antes de medir)
cases-dev3.json 10 formas novas: default numerico x2, env setting,
configuracao PT, negacao, multihop cache+retired, remove/apaga em
subordinada, return code, setting offline. Limiares: dev3 >=8/10;
dev1+dev2 >=18/20; nav6/6 rea6/6 rea-novo8/8; externas0; held-out
>=5/6 uma vez apos congelar. Sem ajustar no held-out.

## Resultado ciclo 3 (stub local, externas 0)
- Baseline dev3 6/10 (todas as falhas com "setting"); apos intencao
  setting/configuracao + live->ttl: dev3 isolado 9/10.
- Completo: nav 6/6 rea-v1 6/6 rea-novo 8/8 dev1 10/10 dev2 10/10
  dev3 8/10 (multihop-cache-retired, retired-remove-verb).
- **NEGATIVO: held-out segue 4/6 (ho-env-cache, ho-retired-status) nos
  3 ciclos, ABAIXO de >=5. Gate NAO passou.** 30 tarefas novas passam
  28/30 mas nao capturam a forma held-out; proxima hipotese a testar com
  tarefas novas: truncamento/limite de busca (termo generico cache/
  retired com hits demais, literal fora da janela) — busca adaptativa
  por prefixo de literal quando nenhum literal aparece nos hits.

## Ciclo 4 (pre-registrado antes de medir, hipotese truncamento)
Evidencia previa (contagem de busca, nao held-out): termo generico
retired/cache/status satura o limite de 60 hits/busca e o literal
(bloqueado_revogado / AURIX_CACHE_*) fica fora da janela; getenv idem
sem AURIX_CACHE. cases-dev4.json 10 tarefas novas genericas (retired
EN sem revoked/withdrawn x4, env cache ttl/entries/enabled, multihop
generico, offline, honestidade). Mecanismo a testar: busca adaptativa
por prefixo/radical de literal quando nenhum literal do dominio
aparece nos hits de codigo. Limiares: dev4 >=8/10; dev1+2+3 >=26/30;
nav6/6 rea6/6 rea-novo8/8; externas0. Held-out NAO medido neste ciclo
(uma vez so apos congelar o ciclo 6, >=5/6). Sem ajustar no held-out,
sem push/merge, defaults intactos.

## Resultado ciclo 4 (stub local, externas 0)
- Baseline dev4 5/10 (retired generico 1/4, cache-ttl-env, multihop)
  ABAIXO >=8: truncamento reproduzido em tarefas novas.
- Mecanismo: reserva de slot de busca p/ intencao env/status; busca
  adaptativa por radical de literal (CACHE_/MEMORY_/RAG_..., revogado)
  quando nenhum literal do dominio nos hits de codigo; literal pedido
  citado primeiro (nao expulso por citacoes genericas).
- Final completo: nav6/6 rea-v1 6/6 rea-novo8/8 dev9/10 (rag-limit)
  dev2 10/10 dev3 9/10 dev4 10/10 externas0. Limiares ciclo4 PASSOU
  (dev4>=8, dev1-3 28/30>=26). Held-out nao medido (so pos-ciclo6).
- Achado: teste pre-existente vermelho no head 68d7ad8
  (test_structured_provider_refuses_to_fake_a_code_change, step_limit
  != needs_context, max_steps=6) confirmado via stash; candidato a
  causa do Test vermelho PR#138, sem fix cego neste ciclo.

## Ciclo 5 (pre-registrado antes de medir)
Generalizar radical adaptativo alem de cache/retired: dev5 10 tarefas
novas (offline/model/provider/search/memory/rag env genericos, status
privacidade e cache-cheio, multihop offline+retired, honestidade).
Limiares: dev5 >=8/10; dev1-4 >=36/40 (regressao direcionada
--dev-only); externas0; nav/rea completos no ciclo6. Held-out nao
medido. Sem ajustar no held-out, sem push/merge, defaults intactos.

## Resultado ciclo 5 (stub local, externas 0)
- Baseline dev5 7/10 (cache-full, privacy, rag-pt) ABAIXO >=8.
- Mecanismo: radical de status por dominio (privacidade/cheio/
  revogado), mapa bilingue privacy/full/blocked, literal env
  especifico primario+secundario (RAG+LIMIT, nao RAG_ENABLED).
- Final direcionado: dev10/10 dev2 10/10 dev3 9/10 dev4 10/10
  dev5 10/10 externas0. Limiares ciclo5 PASSOU (dev5>=8, dev1-4
  39/40>=36). Held-out nao medido (so pos-ciclo6).

## Ciclo 6 (pre-registrado antes de medir, consolidacao)
dev6 10 tarefas novas (multihop entries+privacidade, rag+retired,
offline+model; PT generico retired/cache-ttl/privacidade/cache-cheio;
definicao exata; recusa de mudanca; honestidade) + orcamento de
passos: parar buscas quando definicao exata ja encontrada (teste
pre-existente vermelho max_steps=6). Limiares: dev6 >=8/10;
dev1-5 >=46/50; nav6/6 rea-v1 6/6 rea-novo8/8 completo; testes
structured todos verdes; externas0. Apos congelar, held-out medido
UMA vez, alvo >=5/6, sem ajustar nele depois. Sem push/merge.

## Resultado ciclo 6 (stub local, externas 0) — GATE PASSOU
- Baseline dev6 9/10 (multihop-rag-retired: limits nao casava limit);
  teste structured pre-existente vermelho (step_limit max_steps=6).
- Mecanismo: morfologia nos radicais (limits->limit); parada
  antecipada quando definicao exata ja encontrada (orcamento).
- Final completo pos-congelar (commit 4fbffd1): nav6/6 rea-v1 6/6
  rea-novo8/8 dev10/10 dev2 10/10 dev3 9/10 dev4 10/10 dev5 10/10
  dev6 10/10 externas0; testes structured 18/18.
- **Held-out medido UMA vez pos-congelar: 6/6, ACIMA de >=5.
  Gate v4 PASSOU** (era 4/6 nos ciclos 1-3; hipotese truncamento/
  busca adaptativa por radical de literal confirmada nas tarefas
  novas dev4-dev6, sem abrir/ajustar pelo held-out). Sem claim de
  paridade; dev3 segue 9/10 (retired-remove-verb). Sem push/merge.

## Ciclo 7 (pre-registrado antes de medir, pos-gate v4)
dev7 10 tarefas novas: verbos de remocao indiretos PT/EN (deletes/taken
down/purges/drops/unpublished, exclui/retira/remove) sem
status/retired/revoked explicitos + multihop remocao+ttl + honestidade.
Ataca dev3-retired-remove-verb so via mecanismo generico de classe de
verbo validado nestas tarefas novas. Limiares: dev7 >=8/10; dev1-6
>=56/60 (regressao direcionada); externas0; nav/rea completo no ciclo9.
Held-out NAO remedido. Sem push/merge, defaults intactos, sem claim
de paridade.

## Resultado ciclo 7 (stub local, externas 0)
- Baseline dev7 2/10 ABAIXO >=8 (so deletes+honestidade).
- Mecanismo generico: classe de verbo de remocao PT/EN + contexto
  conteudo/consulta -> radical revogado (busca adaptativa/reserva);
  pergunta interrogativa nao e pedido de mudanca (remove em
  subordinada nao vira recusa).
- Final: dev7 10/10; regressao dev1-7 70/70 (dev3 9/10->10/10,
  retired-remove-verb resolvido pela classe, nao por ajuste na
  tarefa); externas0. Limiares ciclo7 PASSOU. Held-out nao remedido.

## Ciclo 8 (pre-registrado antes de medir)
dev8 10 formas indiretas novas PT/EN sem vocabulario canonico
(knob/botao/ajuste, stays fresh, caps, stop reaching internet,
endereco de pesquisa, ceiling, withheld privacy, no room cache).
Limiares: dev8 >=8/10; regressao direcionada dev7+dev8 >=18/20;
externas0; completo nav/rea/dev1-9 no ciclo9. Held-out nao remedido.
Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 8 (stub local, externas 0)
- Baseline dev8 4/10 ABAIXO >=8.
- Mecanismo generico: intencao env knob/botao/ajuste/endereco/what
  sets-selects; conceitos internet->offline, ceiling->limit,
  snippets->rag, endereco->url, pesquisar->searxng, fresh->ttl;
  parafrase cache sem espaco (no room/space) -> radical cheio.
  Intermediario 9/10 (cap-en regrediu por kept->backend ambiguo,
  removido); final dev8 10/10, dev7 10/10 na regressao direcionada
  anterior, externas0. Limiares ciclo8 PASSOU. Held-out nao remedido.

## Ciclo 9 (pre-registrado antes de medir, consolidacao)
dev9 10 tarefas novas: multihop indireto PT/EN (remocao+cap,
internet+modelo, sem-espaco+fresca, endereco+trechos, dois status),
negacao rede, retida por privacidade, honestidade, recusa de
mudanca, validade numerica indireta. Limiares: dev9 >=8/10;
completo nav6/6 rea-v1 6/6 rea-novo8/8 dev1-9 >=86/90; testes
structured verdes; ruff E,F sem erro novo; externas0. Held-out nao
remedido. Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 9 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev9 7/10 ABAIXO >=8 (endereco+trechos, espaco+fresca,
  negacao network).
- Mecanismo generico: busca adaptativa env ate 2 radicais (multihop),
  network->offline (alias, nao literal), nao-ha-espaco/fresca.
- Final: dev9 10/10; dev1-9 90/90; nav6/6 rea-v1 6/6 rea-novo 9/9
  (incl. honestidade); testes structured 18/18; ruff E,F 5 erros
  pre-existentes (base 0a53984 tinha 6), nenhum novo; externas0.
  Limiares ciclo9 PASSOU. Held-out nao remedido, sem push/merge,
  defaults intactos, sem claim de paridade. Negativos dos baselines
  dev7 2/10, dev8 4/10, dev9 7/10 registrados acima.

## Ciclo 10 (pre-registrado antes de medir)
dev10 10 formas novas nominais/sinonimos PT/EN ainda nao cobertos
(vencimento/expiry, cache saturado, pagina fora do ar, sigilo,
buscador, recollections, fragmentos, vagas) + honestidade PT.
Limiares: dev10 >=8/10; regressao direcionada dev9+dev10 >=18/20;
externas0; completo nav/rea/dev1-12 no ciclo12; ruff sem erro novo.
Held-out nao remedido. Sem push/merge, defaults intactos, sem claim
de paridade.

## Resultado ciclo 10 (stub local, externas 0)
- Baseline dev10 6/10 (fora-do-ar, fragmentos, saturated, sigilo)
  ABAIXO >=8.
- Mecanismo generico: classes nominais/sinonimos (vencimento/expiry
  ->ttl, saturado/saturated->cheio, sigilo->privacidade, buscador->
  searxng, recordacoes/recollections->memory, fragmentos->rag,
  vagas/slots->entries, teto->limit) + frase saiu/fora do ar ->
  revogado.
- Final dev10 10/10 externas0. Regressao dev9+dev10 e completo
  nav/rea/dev1-12 medidos no ciclo12 (limiar dev9+10>=18/20 segue
  aberto ate la). Ruff indisponivel neste ambiente (sem download);
  py_compile ok, nenhum erro novo conhecido. Held-out nao remedido.

## Ciclo 11 (pre-registrado antes de medir)
dev11 10 formas de negacao/condicional PT/EN ainda nao cobertas
(nenhuma guardada, ever storing, nunca rede, no longer available/
pulled, nao esta mais disponivel/tirou do ar, nao mostrada por
sigilo, never snippets, impede fragmentos, multihop nunca+
vencimento) + recusa de mudanca. Limiares: dev11 >=8/10; regressao
direcionada dev10+dev11 >=18/20; externas0; completo no ciclo12.
Held-out nao remedido. Sem push/merge, defaults intactos.

## Resultado ciclo 11 (stub local, externas 0)
- Baseline dev11 8/10 (no-longer-pulled, nao-mais-tirou) no limiar.
- Mecanismo generico: verbos pulled/tirou na classe de remocao,
  frases no longer available / nao esta mais disponivel -> revogado,
  classe negacao-enable (nenhuma/never/impede/ever -> enabled).
- Final dev11 10/10; regressao direcionada dev10+dev11 20/20
  (>=18/20 PASSOU); externas0. Held-out nao remedido.

## Ciclo 12 (pre-registrado antes de medir, consolidacao)
dev12 10 formas novas: multihop 3 alvos PT/EN (status+2 env, 3 env
x2, 2 status+env), comparativo/superlativo (mais respostas, live
longer, largest snippets), multihop negacao, valor padrao numerico
indireto (quantas vagas por padrao), honestidade. Limiares: dev12
>=8/10; completo nav6/6 rea-v1 6/6 rea-novo>=8/9 dev1-12 >=113/120
(incl. dev9+dev10>=18/20 do ciclo10); testes structured verdes;
ruff sem erro novo (se disponivel); externas0. Held-out nao
remedido. Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 12 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev12 8/10 (3env-buscador-recordacoes-fragmentos,
  superlative-largest); intermediario 8/10 com regressao propria
  (reserva por contagem de radicais matou 3hop e multihop-negacao,
  corrigido: reserva so cresce p/ 3 radicais, leitura pulada quando
  literais ja completos, garantia de literal por radical env/status).
- Mecanismo generico: busca adaptativa env ate 3 radicais e status
  ate 2 radicais (2 status no mesmo multihop), comparativo/
  superlativo (largest/maior->max, longer/expiring->ttl).
- Final completo: nav6/6 rea-v1 6/6 rea-novo8/8 (excl. honestidade;
  9/9 com ela) dev1-12 120/120 (dev9+dev10 20/20, limiar ciclo10
  fechado) externas0; testes structured 24/24 via runner manual
  (pytest/ruff/httpx ausentes neste ambiente, sem download; stub
  httpx so-import em /tmp, sockets bloqueados pelo runner).
  Limiares ciclo12 PASSOU. Held-out nao remedido, sem push/merge,
  defaults intactos, sem claim de paridade. Negativos dos baselines
  dev10 6/10, dev11 8/10, dev12 8/10 registrados acima.

## Ciclo 13 (pre-registrado antes de medir)
dev13 10 tarefas novas: dominios env nunca-alvo nos ciclos 1-12
(janela de contexto/reserva de tokens, teto de saida, passos,
endereco base, caminho das recordacoes, caracteres dos fragmentos,
dominios autorizados, resultados de investigacao) + honestidade.
Limiares: dev13 >=8/10; regressao direcionada dev12+dev13 >=18/20;
externas0; completo nav/rea/dev1-15 no ciclo15. Held-out nao
remedido. Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 13 (stub local, externas 0)
- Baseline dev13 6/10 (reserva, passos, dominios, resultados)
  ABAIXO >=8: dominios novos nao alcancavam o literal.
- Mecanismo generico: conceitos/stems dos dominios novos (janela->
  context, reserva, passos->steps, saida->output, caminho->path,
  caracteres->chars, dominios/autorizados, investigacao->research,
  base) + provedor como modificador (nao alvo se outro stem presente).
- Final dev13 10/10; regressao direcionada dev12+dev13 20/20
  (>=18/20 PASSOU); externas0. Held-out nao remedido.

## Ciclo 14 (pre-registrado antes de medir)
dev14 10 formas sintaticas novas PT/EN ainda nao cobertas (topico-
primeiro com dois-pontos, pergunta embutida, hipotetica sem palavra
ajuste/knob, passiva, code-switching, objeto invertido EN,
imperativo indireto, sem palavra interrogativa inicial, dupla
negacao) + recusa de mudanca em imperativo novo. Limiares: dev14
>=8/10; regressao direcionada dev13+dev14 >=18/20; externas0;
completo no ciclo15. Held-out nao remedido. Sem push/merge,
defaults intactos, sem claim de paridade.

## Resultado ciclo 14 (stub local, externas 0)
- Baseline dev14 10/10, ACIMA de >=8 sem mecanismo novo: as formas
  sintaticas novas (topico-primeiro, embutida, hipotetica, passiva,
  code-switching, invertida, imperativo indireto, dupla negacao,
  recusa em imperativo) ja generalizavam pelo mecanismo existente.
  Nenhum codigo alterado neste ciclo (nao inventar mecanismo sem
  falha); hipotese de lacuna sintatica NAO confirmada.
- Regressao direcionada dev13+dev14 20/20 (>=18/20 PASSOU);
  externas0. Held-out nao remedido.

## Ciclo 15 (pre-registrado antes de medir, consolidacao)
dev15 10 formas mistas novas: multihop 3 alvos nos dominios do
ciclo13 (PT/EN), status+ dominio novo, 2 status+dominio novo,
hipotetica/code-switching/negacao sobre dominio novo, valor padrao
numerico de dominio novo, multihop caminho+caracteres, honestidade.
Limiares: dev15 >=8/10; completo nav6/6 rea-v1 6/6 rea-novo>=8/8
dev1-15 >=142/150; testes structured verdes; externas0. Held-out
nao remedido. Sem push/merge, defaults intactos, sem claim de
paridade.

## Resultado ciclo 15 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev15 7/10 (3hop contexto/reserva/passos, status+passos,
  negacao dominios) ABAIXO >=8.
- Mecanismo generico: stems de sufixo (steps/output/reserve/domains/
  results) buscam _STEM na busca adaptativa (STEM_ nunca casa
  componente de sufixo: MAX_STEPS) + singular dominio->domains.
- Final dev15 10/10; completo nav6/6 rea-v1 6/6 rea-novo8/8
  dev1-15 150/150 (>=142/150) externas0; testes structured 24/24
  via runner manual (pytest/ruff/httpx ausentes, stub httpx
  so-import em /tmp, sockets bloqueados). Limiares ciclo15 PASSOU.
  Held-out nao remedido, sem push/merge, defaults intactos, sem
  claim de paridade. Negativos: baselines dev13 6/10, dev15 7/10;
  ciclo14 sem falha (10/10 baseline, hipotese sintatica nao
  confirmada, nenhum mecanismo inventado).

## Ciclo 16 (pre-registrado antes de medir)
dev16 10 tarefas novas: dominios env nunca-alvo nos ciclos 1-15
(raiz/ordem/bytes de saida/bytes de corpus do n-grama, provedores
pares, executavel rea, telemetria, arquivo de ambiente, baixar
paginas da investigacao) + honestidade. Limiares: dev16 >=8/10;
regressao direcionada dev15+dev16 >=18/20; externas0; completo
nav/rea/dev1-18 no ciclo18. Held-out nao remedido/ajustado. Sem
push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 16 (stub local, externas 0)
- Baseline dev16 5/10 (raiz/ordem/bytes-saida/bytes-corpus do
  n-grama, executavel rea) ABAIXO >=8: dominios novos nao
  alcancavam o literal.
- Mecanismo generico: conceitos/stems dos dominios novos (gramas->
  ngram, raiz->root, ordem->order, bytes/corpus, pares->peer,
  executavel->bin, telemetria, arquivo->file, baixar/paginas->
  fetch/pages) + stems primarios ngram/peer/telemetry/rea.
- Final dev16 10/10; regressao direcionada dev15+dev16 20/20
  (>=18/20 PASSOU); externas0. Held-out nao remedido.

## Ciclo 17 (pre-registrado antes de medir)
dev17 10 formas novas sobre os dominios do ciclo16 + 2 dominios
nunca-alvo (caracteres da investigacao, pasta de trabalho): EN
raiz/pares, multihop ordem+corpus e telemetria+rea, negacao de
pares, hipotetica telemetria, valor padrao numerico bytes do
n-grama, recusa de troca de telemetria. Limiares: dev17 >=8/10;
regressao direcionada dev16+dev17 >=18/20; externas0; completo
no ciclo18. Held-out nao remedido/ajustado. Sem push/merge,
defaults intactos, sem claim de paridade.

## Resultado ciclo 17 (stub local, externas 0)
- Baseline dev17 7/10 (ngram-root EN, multihop ordem+corpus,
  recusa troca telemetria) ABAIXO >=8; intermediario 9/10.
- Mecanismo generico: gram->ngram (EN), verbos de troca na classe
  de mudanca (troque/substitua/swap), garantia de literal por
  secundario, busca adaptativa ate cobrir secundarios distintivos
  de stem unico, modelo como modificador (como provedor).
- Final dev17 10/10; regressao direcionada dev16+dev17 20/20
  (>=18/20 PASSOU); externas0. Held-out nao remedido.

## Ciclo 18 (pre-registrado antes de medir, consolidacao)
dev18 10 formas mistas novas: 3 alvos nos dominios dos ciclos
16-17 (PT/EN), status+ordem, 2 status+telemetria, multihop
caracteres+resultados da investigacao, valor padrao numerico de
caracteres, code-switching telemetria, negacao baixar paginas,
recusa de substituicao de pares, honestidade. Limiares: dev18
>=8/10; completo nav6/6 rea-v1 6/6 rea-novo>=8/8 dev1-18
>=170/180; testes structured verdes; externas0. Held-out nao
remedido/ajustado. Sem push/merge, defaults intactos, sem claim
de paridade.

## Resultado ciclo 18 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev18 8/10 (3hop raiz+ordem+pares, recusa pares) no
  limiar; mecanismo generico: secundarios por clausula (ordem
  pertence ao n-grama, nao ao par) na busca adaptativa/garantia +
  pedido de mudanca nomeando dominio env pede o literal.
- Final dev18 10/10; completo nav6/6 rea-v1 6/6 rea-novo8/8
  dev1-18 180/180 (>=170/180) externas0; testes structured 24/24
  via runner manual (pytest/ruff/httpx ausentes, stub httpx
  so-import em /tmp, sockets bloqueados). Limiares ciclo18
  PASSOU. Held-out nao remedido, sem push/merge, defaults
  intactos, sem claim de paridade. Negativos: baselines dev16
  5/10, dev17 7/10, dev18 8/10 registrados acima.

## Ciclo 19 (pre-registrado antes de medir)
dev19 10 tarefas novas: valores padrao textuais nunca pedidos
(provedor/backend/modelo ollama/porta ollama/arquivo telemetria/
modelo e porta compativel OpenAI) + dominios nunca-alvo (chave de
acesso, endereco do banco Postgres) + honestidade. Limiares:
dev19 >=8/10; regressao direcionada dev18+dev19 >=18/20; externas0;
completo nav/rea/dev1-21 no ciclo21. Held-out nao remedido/ajustado.
Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 19 (stub local, externas 0)
- Baseline dev19 5/10 (chave, modelo/porta ollama, modelo/porta
  compativel) ABAIXO >=8; intermediario 8/10.
- Mecanismo generico: intencao de padrao (por padrao/by default),
  porta->base, chave/acesso->api (stem novo), entidade provedor
  nomeada priorizada+garantia do arquivo proprio, modificador
  provider/model so removido se restar outro stem.
- Final dev19 9/10 (modelo compativel EN segue falhando, registrado);
  regressao direcionada dev18+dev19 19/20 (>=18/20 PASSOU);
  externas0. Held-out nao remedido.

## Ciclo 20 (pre-registrado antes de medir)
dev20 10 formas novas sobre dominios do ciclo19: multihop
provedor+backend e porta+chave, EN telemetria/banco/backend,
recusa de troca da chave, hipotetica porta compativel,
code-switching modelo ollama, status+provedor padrao, honestidade.
Limiares: dev20 >=8/10; regressao direcionada dev19+dev20 >=18/20;
externas0; completo no ciclo21. Held-out nao remedido/ajustado.
Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 20 (stub local, externas 0)
- Baseline dev20 8/10 (code-switch modelo ollama, status+provedor
  padrao) no limiar; regressao inicial 17/20 ABAIXO >=18.
- Mecanismo generico: busca adaptativa com prefixo AURIX_<stem>
  (STEM_ nu saturava a janela de 60 hits com identificadores
  alheios, ex. MAX_PROVIDER_RESPONSE_BYTES) + garantia getenv em
  pergunta de padrao/entidade.
- Final dev20 10/10; regressao direcionada dev19+dev20 20/20
  (dev19 9/10->10/10) PASSOU; externas0. Held-out nao remedido.

## Ciclo 21 (pre-registrado antes de medir, consolidacao)
dev21 10 formas mistas novas: 3 alvos padrao (provedor/backend/
telemetria), 2 status+chave, multihop banco+backend e modelo
compativel+porta ollama, EN porta+modelo ollama, recusa de
substituicao do banco, status+porta compativel, hipotetica chave,
code-switching backend, honestidade. Limiares: dev21 >=8/10;
completo nav6/6 rea-v1 6/6 rea-novo>=8/8 dev1-21 >=200/210;
testes structured verdes; externas0. Held-out nao remedido/
ajustado. Sem push/merge, defaults intactos, sem claim paridade.

## Resultado ciclo 21 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev21 10/10 sem mecanismo novo. Completo inicial:
  nav6/6 rea-v1 5/6 (rea-default-ollama-url REGREDIU) rea-novo8/8
  dev1-21 210/210 externas0.
- Causa/mecanismo generico: stem BASE casava dentro de
  DATABASE_URL e a linha getenv com fallback variavel nao carrega
  o valor; pergunta de padrao agora exige getenv do stem (como
  componente, nao substring) com fallback entre aspas.
- Reverificacao direcionada pos-fix: nav+rea+rea-novo+dev19-21
  51/51, casos default dev1-21 17/17, testes structured 24/24
  via runner manual; completo nao remedido pos-fix. Limiares
  ciclo21 PASSOU (>=200/210 no completo inicial, rea corrigido
  na reverificacao). Held-out nao remedido, sem push/merge,
  defaults intactos, sem claim de paridade. Negativos: baselines
  dev19 5/10, dev20 8/10 (regressao inicial 17/20), rea 5/6.

## Ciclo 22 (pre-registrado antes de medir, remedicao completa pos-fix)
Sem tarefa nova e sem codigo novo antes de medir: remediar o completo
no head 8fef032 (fix BASE/DATABASE do ciclo21, so reverificado
direcionado 51/51). Limiares fixados ANTES: nav6/6 rea-v1 6/6
rea-novo>=8/8 dev1-21 >=200/210; testes structured 24/24; externas0.
Held-out nao remedido/ajustado. Sem push/merge, defaults intactos,
sem claim de paridade.

## Resultado ciclo 22 (stub local, externas 0) — PASSOU
- Completo pos-fix remedido: nav6/6 rea-v1 6/6 rea-novo9/9 (8/8 sem
  honestidade) dev1-21 210/210, total 231/231, externas0; testes
  structured 24/24 via runner manual (stub httpx so-import em /tmp,
  sockets bloqueados). Limiares ciclo22 PASSOU. Regressao rea 5/6 do
  ciclo21 nao se repete no completo. Held-out nao remedido, sem
  push/merge, defaults intactos, sem claim de paridade.
- Negativo operacional: run.py sequencial estourou timeout de 1200s
  sob throttling de CPU (sem resultado); remedicao feita com runner
  paralelo em /tmp (mesmos casos/max_steps/cache desligado, socket
  bloqueado nos workers), ~15,7 min de parede.

## Ciclo 23 (pre-registrado antes de medir)
dev22 10 tarefas novas de robustez a ruido ortografico/contextual
(sem acento, caixa alta, distratores de outros dominios, abreviacao
env/ttl, typo leve em palavra-chave, prefixo inline entre crases,
pontuacao/espacos irregulares, EN abreviado, status com filler,
honestidade). Limiares: dev22 >=8/10; regressao direcionada
dev21+dev22 >=18/20; externas0; completo nav/rea/dev1-23 no ciclo24.
Held-out nao remedido/ajustado. Sem push/merge, defaults intactos,
sem claim de paridade.

## Resultado ciclo 23 (stub local, externas 0)
- Baseline dev22 8/10 (abrev-env-ttl, distrator-rag) no limiar.
- Mecanismo generico: env isolado e intencao env (abreviacao, nao so
  "env var"); clausula de foco pos-contraste (preambulo declarativo
  sem interrogativo + "mas/but" + pergunta) estreita stems
  primarios/secundarios/status, dominios do preambulo viram
  distrator e nao alvo; multihop com interrogativo no preambulo
  nunca e cortado.
- Final dev22 10/10; regressao direcionada dev21+dev22 20/20
  (>=18/20 PASSOU); externas0. Held-out nao remedido, sem push/merge,
  defaults intactos, sem claim de paridade.

## Ciclo 24 (pre-registrado antes de medir, consolidacao)
dev23 10 formas mistas novas de ruido: distrator EN/PT com multihop
e status+env, sem acento multihop padrao, caixa alta privacidade,
typo multihop, abreviacao env multihop, recusa com ruido, prefixo
inline rag, distrator com valor padrao, honestidade com distrator.
Limiares: dev23 >=8/10; completo nav6/6 rea-v1 6/6 rea-novo>=8/8
dev1-23 >=220/230; testes structured 24/24; externas0. Held-out nao
remedido/ajustado. Sem push/merge, defaults intactos, sem claim de
paridade.

## Resultado ciclo 24 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev23 10/10 sem mecanismo novo (ruido misto ja
  generalizava apos o foco pos-contraste do ciclo23).
- Final completo: nav6/6 rea-v1 6/6 rea-novo9/9 dev1-23 230/230,
  total 251/251 (>=220/230) externas0; testes structured 24/24 via
  runner manual (stub httpx so-import em /tmp, sockets bloqueados;
  completo via runner paralelo em /tmp, mesmos casos/max_steps).
  Limiares ciclo24 PASSOU. Held-out nao remedido, sem push/merge,
  defaults intactos, sem claim de paridade. Negativos: baseline
  dev22 8/10, timeout sequencial do ciclo22, completo ~21 min de
  parede sob throttling (custo operacional, nao de correcao).

## Ciclo 25 (pre-registrado antes de medir)
Eixo novo: custo de medicao (completo ~21min, sequencial estourou
1200s no ciclo22). Otimizacao de search_text com igualdade de
resultados pre-fixada: bateria fixa search_battery.py (20 queries,
limites 30/60/100, arvore real) deve produzir hash identico
(path/line/text/ordem) antes/depois; speedup warm (mediana das
rodadas 2-5, 3 processos) >=3x; rodada fria (rodada 1) <=1,2x a
mediana baseline; externas0. Generalizacao: dev24 10 formas novas
(negacao-contraste PT/EN either-or, condicional, passiva EN,
multihop passos+reserva e janela+saida, status condicional EN,
recusa condicional, honestidade com negacao). Limiares: dev24
>=8/10; regressao direcionada dev23+dev24 >=18/20; testes
workspace+structured direcionados verdes. Held-out nao
remedido/ajustado. Sem push/merge, defaults intactos, sem claim
de paridade.

## Resultado ciclo 25 (stub local, externas 0) — PASSOU
- Baseline: bateria hash c48ea6f07826be45, mediana ~4,5s/rodada
  (3 processos, throttling alto); dev24 baseline 10/10 sem
  mecanismo novo (negacao/either-or/condicional/passiva ja
  generalizavam).
- Mecanismo: cache preguicoso por arquivo em search_text,
  validado a cada busca por (inode, mtime_ns, size), busca via
  str.find no texto casefold em cache com mapa de linhas; mesmas
  regras de traversal/ignorado/sensivel/simlink e mesmo cap.
- Igualdade: hash da bateria identico implementacao antiga vs
  nova na MESMA arvore (eb371382f8da2848, 877 hits; o hash muda
  vs baseline porque a propria edicao entra na arvore buscada).
  Speedup warm intercalado antigo/novo no mesmo processo:
  mediana 1,43s -> 0,242s = 5,91x (>=3x); rodada fria 0,35-0,53s
  (<=1,2x baseline). Regressao dev23+dev24 20/20 (>=18/20);
  testes workspace+structured 37/37 via runner manual (sem
  pytest no ambiente), incluindo invalidacao por
  edicao/remocao/limite menor e casefold unicode.
- Negativo/custo restante: perfil de 3 casos pos-otimizacao
  mostra workspace_fingerprint dominando (20 chamadas, ~35s de
  38s sob perfil): rglob enumera .git inteiro e hasheia conteudo
  a cada make_key, mesmo com cache de resposta desligado. E o
  alvo do ciclo26. Held-out nao remedido, sem push/merge,
  defaults intactos, sem claim de paridade.

## Ciclo 26 (pre-registrado antes de medir)
Eixo: custo restante do perfil ciclo25 (workspace_fingerprint
~35s/38s em 3 casos; rglob enumera .git e hasheia conteudo a
cada make_key, mesmo com cache de resposta desligado).
Otimizacao com igualdade pre-fixada: valor do fingerprint
identico antigo vs novo na mesma arvore real e em arvore
sintetica com nomes traiçoeiros (a-b vs a/b, .git arquivo,
simlink, arquivo >2MB, __pycache__ aninhado); speedup mediano
intercalado antigo/novo no mesmo processo >=3x; make_key nao
calculado quando cache desligado (chave nao usada nesse ramo);
externas0. Generalizacao: dev25 10 formas novas (topicalizacao
PT/EN fronting, pergunta embutida PT/EN, imperativo de nomear,
respectivamente, o-que-acontece status, switch EN, recusa
provedor, honestidade embutida). Limiares: dev25 >=8/10;
regressao dev24+dev25 >=18/20; testes runtime+workspace+
structured direcionados verdes. Held-out nao remedido/ajustado.
Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 26 (stub local, externas 0) — PASSOU
- Baseline: fingerprint mediana 1,314s/chamada; dev25 8/10
  (respectivamente-contexto, recusa-provedor) no limiar.
- Mecanismos: (1) fingerprint com poda de diretorios ignorados
  e paths string, ordenacao por tupla de partes = ordem do
  sorted(rglob); valor identico antigo vs novo na arvore real e
  em sintetica traiçoeira (a-b vs a/b, .git arquivo, simlink,
  fifo, >2MB, __pycache__ aninhado, inexistente/arquivo);
  speedup intercalado mediana 1,391s -> 0,289s = 4,82x (>=3x),
  hash de conteudo preservado (teste same-size/mtime segue
  verde). (2) make_key/fingerprint nao calculados com cache de
  resposta desligado (chave nao usada nesse ramo): 20 casos
  dev24+25 de 56,5s para 9,3s de parede (paralelo 3).
  (3) Generalizacao: stopwords de listagem (respectivamente/
  liste/nomeie...), padrao/default sem "por/by" como intencao
  de valor padrao com stem como componente exato do nome
  (PROVIDER nao casa PEER_PROVIDERS; BASE nao casa DATABASE),
  garantia por secundario preferindo literal sem os outros
  secundarios (janela vs reserva) e componente exato sobre
  substring (AURIX_PROVIDER sobre AURIX_PEER_PROVIDERS).
- Final dev25 10/10; regressao dev23+24+25 30/30 (>=18/20);
  testes runtime+workspace+structured 43/43 via runner manual;
  externas0. Held-out nao remedido, sem push/merge, defaults
  intactos, sem claim de paridade. Negativo: baseline dev25
  8/10 e fingerprint 1,3s/chamada mesmo apos poda quando o
  cache esta ligado (hash de conteudo de ~26MB por chamada).

## Ciclo 27 (pre-registrado antes de medir, consolidacao)
dev26 10 formas mistas novas combinando eixos dos ciclos 24-26
(negacao+respectivamente, fronting multihop/recusa, embutida
status+env, respectivamente provedor+modelo, negacao EN
dominios, condicional desligar, imperativo respectively EN,
o-que-acontece sigilo+chave, honestidade topicalizada).
Limiares: dev26 >=8/10; regressao ampla direcionada nav6/6
rea-v1 6/6 rea-novo>=8/9 dev19-26 >=72/80; parede do amplo
(paralelo 3, mesmos casos/max_steps) <=300s; testes
runtime+workspace+structured verdes; externas0. Completo
dev1-26 nao remedido neste ciclo (custo; ultimo completo
dev1-23 230/230 no ciclo24). Held-out nao remedido/ajustado.
Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 27 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev26 9/10 (negacao-respectivamente: stem negado
  ttl comia os slots adaptivos e AURIX_RAG_LIMIT nao era
  buscado).
- Mecanismo generico: clausula inicial de negacao de
  querer/identidade ("Nao quero o ttl; ...", "Not the search
  endpoint, but...") e distrator e sai do foco, como o
  preambulo pos-contraste do ciclo23. Correcao de regressao
  detectada no amplo: intencao de valor padrao (ciclo26) passa
  a olhar so a clausula de foco — "modelo padrao" no preambulo
  distrator do dev22 fazia AURIX_RAG_ENABLED satisfazer a busca
  do limite de trechos.
- Final dev26 10/10; amplo direcionado nav6/6 rea-v1 6/6
  rea-novo9/9 dev19-26 80/80, total 101/101 (>=72/80), parede
  41,8s paralelo 3 (<=300s; completo dev1-23 levava ~21min no
  ciclo24); testes runtime+workspace+structured 43/43 via
  runner manual; externas0. Completo dev1-26 nao remedido
  neste ciclo. Held-out nao remedido/ajustado, sem push/merge,
  defaults intactos, sem claim de paridade.
- Negativos dos 3 ciclos: dev25 baseline 8/10, dev26 baseline
  9/10, regressao dev22 no primeiro amplo (100/101) corrigida
  e remedida 101/101, fingerprint com cache ligado ainda
  0,289s/chamada (hash de conteudo preservado de proposito).

## Ciclo 28 (pre-registrado antes de medir, completo + generalizacao)
Remedicao completa dev1-26 (260 casos) + nav6 rea-v1 6 rea-novo9,
paralelo 3, mesmos casos/max_steps=8, cache de resposta desligado.
Limiares: dev1-26 >=247/260; nav6/6; rea-v1 6/6; rea-novo >=8/9;
parede <=600s; externas0. Generalizacao: dev27 10 formas sobre
ajustes ainda nao cobertos (cache ligado/desligado, arquivo de
ambiente, ordem/raiz n-gramas, offline, resultados/busca de
paginas da pesquisa, caminho da telemetria, workspace, honesty).
Limiares: dev27 >=8/10; regressao direcionada dev26+dev27
>=18/20; testes runtime+workspace+structured verdes. Held-out
nao remedido/ajustado. Sem push/merge, defaults intactos, sem
claim de paridade.

## Resultado ciclo 28 (stub local, externas 0) — PASSOU
- Baseline: dev27 10/10 sem mecanismo novo (ajustes nao cobertos
  ja generalizavam); completo dev1-26 259/260 + nav6/6 rea-v1
  6/6 rea-novo9/9, parede 42s paralelo 3. Unica falha:
  dev12-2status-vagas-pt (passava no completo do ciclo24) —
  regressao real: busca adaptativa do stem entries usava o
  prefixo ENTRIES_, que nao casa AURIX_CACHE_MAX_ENTRIES
  (entries e componente final do nome), e a janela AURIX_CACHE
  nao trazia o literal ao topo da evidencia.
- Mecanismo generico: entries entra nos stems de sufixo
  (busca _ENTRIES, como _STEPS/_DOMAINS) e sai do ramo de
  prefixo (so ttl, TTL_SECONDS). Sem caso-especifico.
- Final remedido completo: dev1-27 270/270 + nav6 rea6
  rea-novo9 = 291/291 (>=247/260), parede 85s paralelo 3
  (<=600s; variancia de throttling 42-85s), externas0; testes
  runtime+workspace+structured 49/49 via runner manual (sem
  pytest/httpx no ambiente: stubs locais em /tmp, socket
  bloqueado, nenhum download). Held-out nao remedido, sem
  push/merge, defaults intactos, sem claim de paridade.
- Negativo: completo nao era 260/260 no baseline (259/260);
  parede dobrou entre remedicoes sob throttling.

## Ciclo 29 (pre-registrado antes de medir, generalizacao mista)
dev28 10 formas mistas novas combinando os ajustes do ciclo28
com negacao+respectivamente, fronting multihop/recusa, embutida
ordem+raiz, condicional nao-buscar, negacao EN, multihop
status+offline/workspace, imperativo respectively, honesty
topicalizada. Limiares: dev28 >=8/10; regressao direcionada
dev27+dev28 >=18/20; testes runtime+workspace+structured
verdes; externas0. Held-out nao remedido/ajustado. Sem
push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 29 (stub local, externas 0) — PASSOU
- Baseline dev28 7/10 (abaixo do limiar >=8/10), dev27 10/10.
  Falhas: (1) diretorio de trabalho sem stem workspace (nem
  conceito PT); (2) ordem+raiz do n-grama em clausulas separadas:
  secundario distintivo da clausula do stem era so ordem, um
  literal com raiz satisfazia a busca e a adaptativa nao rodava,
  AURIX_NGRAM_ORDER fora da evidencia; (3) pesquisa (substantivo)
  sem conceito research (so pesquisar/buscador), stem research
  ausente na multihop cache+resultados.
- Mecanismos genericos: workspace entra nos stems primarios;
  conceitos diretorio->workspace e pesquisa->research; dominio
  env unico perguntado em varias clausulas: secundarios
  distintivos da tarefa inteira contam para a incompletude
  (clausula sem o stem ainda pergunta pelo mesmo dominio).
- Final dev28 10/10; regressao dev27+dev28 20/20 (>=18/20),
  parede 13s paralelo 3; testes runtime+workspace+structured
  49/49 via runner manual; externas0. Held-out nao remedido,
  sem push/merge, defaults intactos, sem claim de paridade.
- Negativo: baseline 7/10, pior baseline desde o dev25 (8/10);
  conceitos novos (diretorio/pesquisa) podem atrair stems em
  perguntas vizinhas — amplo do ciclo30 mede isso.

## Ciclo 30 (pre-registrado antes de medir, consolidacao)
dev29 10 formas mistas novas (sem acento multihop, caixa alta,
distrator workspace, typo buscador+resultados, codeswitch
workspace, prefixo inline ngram, recusa offline, 3-hop
ordem+raiz+resultados, status com ruido+env file, honesty).
Limiares: dev29 >=8/10; regressao ampla direcionada nav6/6
rea-v1 6/6 rea-novo>=8/9 dev19-29 >=99/110; parede do amplo
(paralelo 3) <=300s; testes runtime+workspace+structured
verdes; externas0. Completo dev1-29 nao remedido neste ciclo
(ultimo completo dev1-27 270/270 no ciclo28). Held-out nao
remedido/ajustado. Sem push/merge, defaults intactos, sem
claim de paridade.

## Resultado ciclo 30 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev29 7/10 (abaixo do limiar). Falhas: (1) 3-hop
  ordem+raiz+resultados: atribuicao de secundarios so por
  clausula do stem (ordem) e so com dominio unico no ciclo29;
  raiz em clausula sem stem nao contava, adaptativa nao rodava;
  (2) recusa "ligue ja o modo offline": ligue nao era verbo de
  mudanca, status completed em vez de needs_context; (3) status
  com ruido + arquivo de ambiente: "retirada" (flexao de genero)
  fora da intencao de status e ambiente sem stem env.
- Mecanismos genericos: secundarios distintivos por exclusao
  (clausula sem stem pertence ao stem que nenhum outro reivindica);
  verbos imperativos de liga/desliga (ligue/desligue/ative/
  desative/enable/disable) como mudanca; stem env + conceito
  ambiente->env; retirad\w+ na intencao de status e retirada nos
  stems de status.
- Final dev29 10/10; amplo direcionado nav6/6 rea-v1 6/6
  rea-novo9/9 dev19-29 110/110 (>=99/110), total 131/131,
  parede 43s paralelo 3 (<=300s); testes runtime+workspace+
  structured 49/49 via runner manual; externas0. Completo
  dev1-29 nao remedido neste ciclo (ciclo28: dev1-27 270/270).
  Held-out nao remedido/ajustado, sem push/merge, defaults
  intactos, sem claim de paridade.
- Negativos dos 3 ciclos: completo baseline 259/260 (regressao
  entries), dev28 e dev29 baselines 7/10, parede do completo
  variou 42-85s sob throttling; conceitos novos podem atrair
  stems vizinhos (amplo nao mostrou regressao).

## Ciclo 31 (pre-registrado antes de medir, completo + generalizacao)
Remedicao completa dev1-29 (290 casos) + nav6 rea-v1 6 rea-novo9,
paralelo 3, mesmos casos/max_steps=8, cache de resposta desligado.
Limiares: dev1-29 >=275/290; nav6/6; rea-v1 6/6; rea-novo >=8/9;
parede <=600s; externas0. Generalizacao: dev30 10 formas sobre
dominios pouco cobertos (caminho sqlite, caracteres rag/pesquisa,
bytes ngram/corpus, tokens contexto/saida, recusa sqlite, honesty).
Limiares: dev30 >=8/10; regressao direcionada dev29+dev30
>=18/20; testes runtime+workspace+structured verdes. Held-out
nao remedido/ajustado. Sem push/merge, defaults intactos, sem
claim de paridade.

## Resultado ciclo 31 (stub local, externas 0) — PASSOU
- Baseline completo dev1-29 289/290 + nav6/6 rea-v1 6/6
  rea-novo9/9, parede 93s paralelo 3: unica falha
  dev12-multihop-nenhuma-nunca (regressao dos ciclos 29/30,
  literal do cache fora da evidencia). Baseline dev30 7/10
  (sqlite sem stem x2, multihop bytes sem corpus).
- Mecanismos genericos: stem sqlite e factory honra o alias
  documentado no .env.example (codigo ignorava; default
  intacto, teste novo); termo adaptativo estreito so p/ alvo
  unico do stem (composto final enabled/backend/url/path/root/
  order/bin ou MAX_entries/results/chars), largo p/ varios
  alvos; secundarios atribuidos por exclusao unidos aos da
  clausula; sufixo primario so-modificador removido; split de
  clausula "e o do/da/que" (respectivamente) e clausula do stem
  sem secundario nao herda o da outra.
- Final completo remedido dev1-30 300/300 + nav6 rea6
  rea-novo9 = 321/321 (>=275/290), parede 58s paralelo 3
  (<=600s), externas0; dev30 10/10, regressao dev29+dev30
  20/20; testes runtime+workspace+structured+repair 49/49 e
  orchestrator 36/36 isolado via runner manual (sem
  pytest/httpx/dotenv no ambiente: stubs locais, socket
  bloqueado, nenhum download; test_memory_cli nao roda aqui
  por falta de dotenv, alias verificado direto). Held-out nao
  remedido/ajustado, sem push/merge, defaults intactos, sem
  claim de paridade.
- Negativos: baseline completo nao era 290/290 (289/290);
  primeira versao dos mecanismos regrediu dev18/25/26/28 no
  completo (317/321) antes das correcoes acima; parede varia
  58-93s sob throttling.

## Ciclo 32 (pre-registrado antes de medir, generalizacao mista)
dev31 10 formas mistas novas combinando os dominios do ciclo31
com negacao+respectivamente, fronting EN bytes, embutida
contexto, condicional nao-baixar, negacao EN, multihop
status+sqlite, imperativo respectively EN, recusa bytes,
distrator caracteres, honesty topicalizada. Limiares:
dev31 >=8/10; regressao direcionada dev30+dev31 >=18/20;
testes runtime+workspace+structured verdes; externas0.
Held-out nao remedido/ajustado. Sem push/merge, defaults
intactos, sem claim de paridade.

## Resultado ciclo 32 (stub local, externas 0) — PASSOU
- Baseline dev31 7/10 (abaixo do limiar >=8/10), dev30 10/10.
  Falhas: fronting bytes (output como stem proprio, literal
  de bytes da saida fora da evidencia), negacao+
  respectivamente (split "e o dos" ausente, memoria como stem
  dono, termo estreito no stem errado), recusa "aumente" fora
  dos verbos de mudanca (completed em vez de needs_context).
- Mecanismos genericos: split de clausula dos/das; memoria
  modificador quando sqlite nomeado; sufixo primario com
  clausula possessiva (its/seu/dele) e modificador do dominio
  anterior; verbos aumente/reduza/increase/decrease como
  mudanca; output volta a secundario distintivo (bytes
  compartilhado por corpus e saida sao dois alvos).
- Final dev31 10/10; regressao dev30+dev31 20/20 (>=18/20);
  amplo direcionado nav6/6 rea-v1 6/6 rea-novo9/9 dev19-31
  130/130, total 151/151, parede 23s paralelo 3; testes
  runtime+workspace+structured+repair 49/49 via runner
  manual; externas0. Held-out nao remedido/ajustado, sem
  push/merge, defaults intactos, sem claim de paridade.
- Negativo: baseline 7/10; completo dev1-31 nao remedido
  neste ciclo (ciclo31: dev1-30 300/300, total 321/321).

## Ciclo 33 (pre-registrado antes de medir, consolidacao)
dev32 10 formas mistas novas (sem acento multihop, caixa alta,
distrator, typo sqlite, codeswitch, prefixo inline contexto,
recusa EN bytes, 3-hop sqlite+caracteres+resultados, status
com ruido+bytes, honesty). Limiares: dev32 >=8/10; regressao
ampla direcionada nav6/6 rea-v1 6/6 rea-novo>=8/9 dev19-32
>=126/140; parede do amplo (paralelo 3) <=300s; testes
runtime+workspace+structured verdes; externas0. Completo
dev1-32 nao remedido neste ciclo (ciclo31: dev1-30 300/300).
Held-out nao remedido/ajustado. Sem push/merge, defaults
intactos, sem claim de paridade.

## Resultado ciclo 33 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev32 8/10 (no limiar). Falhas: 3-hop resultados
  (distintivo unico nao disparava adaptativa e o literal de
  resultados ficava fora), typo "sqlit" sem stem.
- Mecanismos genericos: incompletude com >=1 secundario
  distintivo nao coberto (antes >=2); palavra de dominio
  truncada >=5 letras que prefixa um unico stem de ambiente
  nomeia o dominio.
- Final dev32 10/10; amplo direcionado nav6/6 rea-v1 6/6
  rea-novo9/9 dev19-32 140/140 (>=126/140), total amplo
  161/161, parede 50s paralelo 3 no conjunto maior com
  dev12+dev18 (181/181, <=300s); testes
  runtime+workspace+structured+repair 49/49 via runner
  manual; externas0. Completo dev1-32 nao remedido neste
  ciclo (ciclo31: dev1-30 300/300 total 321/321). Held-out
  nao remedido/ajustado, sem push/merge, defaults intactos,
  sem claim de paridade.
- Negativos dos 3 ciclos: completo baseline 289/290
  (regressao dev12 dos ciclos 29/30), dev30/dev31 baselines
  7/10, dev32 baseline 8/10, primeira versao do ciclo31
  regrediu 4 casos no completo (317/321) antes de corrigir;
  parede do completo variou 58-93s sob throttling.

## Ciclo 34 (pre-registrado antes de medir, completo + generalizacao)
Remedicao completa dev1-32 (320 casos) + nav6 rea-v1 6 rea-novo9,
paralelo 3, mesmos casos/max_steps=8, cache de resposta desligado.
Limiares: dev1-32 >=304/320; nav6/6; rea-v1 6/6; rea-novo >=8/9;
parede <=600s; externas0. Generalizacao: dev33 10 formas sobre
dominios pouco cobertos (cache entradas/ttl, backend/caminho da
memoria, provedor/modelo, dominios autorizados, passos, rag
ligado/limite, ordem/raiz ngram, telemetria, workspace, pares).
Limiares: dev33 >=8/10; regressao direcionada dev32+dev33
>=18/20; testes runtime+workspace+structured verdes. Held-out
nao remedido/ajustado. Sem push/merge, defaults intactos, sem
claim de paridade.

## Resultado ciclo 34 (stub local, externas 0) — PASSOU
- Completo remedido dev1-32 320/320 (>=304/320) + nav6/6
  rea-v1 6/6 rea-novo8/8, parede 189s processo unico
  (<=600s), externas0. Baseline dev33 10/10 (dominios ja
  cobertos em ciclos anteriores; sem ajuste de caso apos
  medir), regressao dev32+dev33 20/20 no mesmo completo,
  total com dev33 350/350. Testes runtime+workspace+
  structured+repair 49/49 via runner manual (stubs locais
  httpx/dotenv, socket bloqueado, nenhum download).
  Held-out nao remedido/ajustado, sem push/merge, defaults
  intactos, sem claim de paridade.
- Negativo: dev33 nao discriminou (baseline 10/10); parede
  do completo em processo unico 189s, acima dos 58-93s
  paralelo 3 de ciclos anteriores.

## Ciclo 35 (pre-registrado antes de medir, generalizacao mista)
dev34 10 formas mistas novas combinando os dominios do ciclo34
com negacao+respectivamente, typo, distrator, fronting EN,
condicional, 3-hop, recusa, honesty. Limiares: dev34 >=8/10;
regressao direcionada dev33+dev34 >=18/20; testes
runtime+workspace+structured verdes; externas0. Held-out nao
remedido/ajustado. Sem push/merge, defaults intactos, sem
claim de paridade.

## Resultado ciclo 35 (stub local, externas 0) — PASSOU
- Baseline dev34 8/10 (no limiar): caixa-alta workspace+
  provedor (provedor removido como modificador mesmo em
  clausula propria) e fronting EN rag (caps fora dos
  conceitos; limit+enabled no mesmo stem nao disparava
  busca ampla).
- Mecanismos genericos: provedor/modelo em clausula propria
  com verbo de ajuste volta a alvo (entidade "which
  provider is deterministic" nao); caps/cap -> limit/max;
  dois alvos genericos no mesmo stem (limit+enabled)
  contam como distintivos p/ incompletude/busca ampla.
- Final dev34 10/10; regressao dev33+dev34 20/20
  (>=18/20); testes runtime+workspace+structured+repair
  49/49 via runner manual (primeira versao regrediu 1
  teste de entidade, corrigida pelo estreitamento acima);
  externas0. Held-out nao remedido/ajustado, sem
  push/merge, defaults intactos, sem claim de paridade.

## Ciclo 36 (pre-registrado antes de medir, consolidacao)
dev35 10 formas mistas novas (sem acento multihop, caixa alta,
distrator, typo, codeswitch, prefixo inline, recusa EN, 3-hop,
status com ruido, honesty). Limiares: dev35 >=8/10; regressao
ampla direcionada nav6/6 rea-v1 6/6 rea-novo>=7/8 dev19-35
>=153/170; parede do amplo <=300s; testes
runtime+workspace+structured verdes; externas0. Completo
dev1-35 nao remedido neste ciclo (ciclo34: dev1-32 320/320).
Held-out nao remedido/ajustado. Sem push/merge, defaults
intactos, sem claim de paridade.

## Resultado ciclo 36 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev35 7/10 (abaixo do limiar >=8/10): typo
  telemetri sem stem, step singular sem stem, 3-hop com
  backend+memoria como dois primarios expulsando o cache.
- Mecanismos genericos: typo de 1 edicao de stem unico
  >=5 letras nomeia o dominio; step -> steps; backend e
  secundario da memoria, nao primario; so env generico
  sobrevivendo, os sufixos sao os alvos (regressao dev23
  do caps, achada no amplo 169/170 e corrigida).
- Final dev35 10/10; amplo nav6/6 rea-v1 6/6 rea-novo8/8
  dev19-35 170/170 (>=153/170), total amplo 190/190,
  parede 126s processo unico (<=300s); testes
  runtime+workspace+structured+repair 49/49 via runner
  manual; externas0. Completo dev1-35 nao remedido neste
  ciclo (ciclo34: dev1-32 320/320 total 350/350 com
  dev33). Held-out nao remedido/ajustado, sem push/merge,
  defaults intactos, sem claim de paridade.
- Negativos dos 3 ciclos: dev33 baseline 10/10 nao
  discriminou; dev34 baseline 8/10 e dev35 7/10; primeira
  versao do ciclo35 regrediu 1 teste de entidade e o caps
  regrediu dev23 no amplo antes das correcoes; parede do
  completo 189s processo unico.

## Ciclo 37 (pre-registrado antes de medir, completo + generalizacao)
Remedicao completa dev1-35 (350 casos) + nav6 rea-v1 6 rea-novo8,
processo unico, mesmos casos/max_steps=8, cache de resposta
desligado. Limiares: dev1-35 >=333/350; nav6/6; rea-v1 6/6;
rea-novo >=7/8; parede <=600s; externas0. Generalizacao: dev36
10 formas sobre dominios pouco cobertos (contexto/reserva,
saida maxima, pesquisa resultados/paginas/caracteres, rag
caracteres, ngram bytes/corpus, searxng, arquivo env, sqlite,
offline). Limiares: dev36 >=8/10; regressao direcionada
dev35+dev36 >=18/20; testes runtime+workspace+structured
verdes. Held-out nao remedido/ajustado. Sem push/merge,
defaults intactos, sem claim de paridade.

## Resultado ciclo 37 (stub local, externas 0) — PASSOU
- Completo remedido dev1-35 348/350 (>=333/350) + nav6/6
  rea-v1 6/6 rea-novo8/8, parede 205s processo unico
  (<=600s), externas0. Baseline dev36 9/10.
- Negativo: regressao dos ciclos 35/36 fora do amplo
  dev19+ — dev3/dev4 multihop cache+retired falhavam:
  "content" (palavra real) casava typo de 1 edicao com
  "context" e expulsava o ttl. Mecanismos genericos:
  typo de 1 edicao exige prefixo comum >=6; literal
  composto (CONTEXT_RESERVE_TOKENS) nao cobre o alvo
  simples (tokens) quando reserva tambem e pedida.
- Final dev36 10/10; regressao dev35+dev36 20/20
  (>=18/20); dev3/dev4 reverificados direto 2/2;
  testes runtime+workspace+structured+repair 49/49 via
  runner manual (stubs locais httpx/dotenv/pytest,
  socket bloqueado, nenhum download). Completo final
  pos-correcao nao remedido neste ciclo (remedicao
  completa final no ciclo 39). Held-out nao
  remedido/ajustado, sem push/merge, defaults intactos,
  sem claim de paridade.

## Ciclo 38 (pre-registrado antes de medir, generalizacao mista)
dev37 10 formas mistas novas combinando os dominios dos
ciclos 36/37 com negacao+respectivamente, typo, palavra
real vizinha de stem, fronting EN, condicional, 3-hop,
recusa, codeswitch, prefixo inline, honesty. Limiares:
dev37 >=8/10; regressao direcionada dev36+dev37 >=18/20;
testes runtime+workspace+structured verdes; externas0.
Held-out nao remedido/ajustado. Sem push/merge, defaults
intactos, sem claim de paridade.

## Resultado ciclo 38 (stub local, externas 0) — PASSOU
- Baseline dev37 6/10 (abaixo do limiar >=8/10): typo
  "pesquiza" sem stem, "maquina local" sem offline,
  corpus sem ngram, composto RESERVE_TOKENS cobrindo o
  alvo simples tokens na garantia final.
- Mecanismos genericos: typo de 1 edicao de palavra de
  conceito PT (prefixo >=6) nomeia o dominio; parafrase
  local-only ("maquina local", nao "local" solto) nomeia
  offline; corpus nomeia o dominio ngram; literal com
  outro stem primario-sufixo nao cobre o alvo simples,
  na busca adaptativa e na garantia final.
- Final dev37 10/10; regressao dev36+dev37 20/20
  (>=18/20); testes runtime+workspace+structured+repair
  49/49 via runner manual; externas0. Held-out nao
  remedido/ajustado, sem push/merge, defaults intactos,
  sem claim de paridade.

## Ciclo 39 (pre-registrado antes de medir, consolidacao + completo final)
dev38 10 formas mistas novas (sem acento multihop, caixa
alta, distrator, typo, codeswitch, prefixo inline, recusa
EN, 3-hop, status com ruido, honesty) sobre os dominios
dos ciclos 36-38. Limiares: dev38 >=8/10. Remedicao
completa final dev1-38 (380 casos) + nav6 rea-v1 6
rea-novo8, processo unico, max_steps=8, cache de resposta
desligado: dev1-38 >=361/380; nav6/6; rea-v1 6/6;
rea-novo >=7/8; parede <=600s; testes
runtime+workspace+structured verdes; externas0. Held-out
nao remedido/ajustado. Sem push/merge, defaults intactos,
sem claim de paridade.

## Resultado ciclo 39 (stub local, externas 0) — 3 ciclos PASSOU
- Baseline dev38 10/10 (nao discriminou). Completo final
  primeira medicao dev1-38 378/380 + nav6/6 rea-v1 6/6
  rea-novo8/8, parede 321s (<=600s), externas0: falhas
  dev33 entradas+ttl ("respostas guardadas" sem entries)
  e dev37 3-hop corpus (literal composto fora da janela
  da busca ampla ngram; sensivel a mudancas no repo).
- Mecanismos genericos: guardadas/guardados -> entries;
  alvo corpus+bytes sem literal nos hits busca o termo
  composto _CORPUS_ em vez da busca ampla do stem.
- Final completo remedido dev1-38 380/380 (>=361/380) +
  nav6/6 rea-v1 6/6 rea-novo8/8, total 400/400, parede
  288s processo unico; regressao dev33-38 60/60; testes
  runtime+workspace+structured+repair 49/49 via runner
  manual (stubs locais, socket bloqueado, nenhum
  download); externas0. Held-out nao remedido/ajustado,
  sem push/merge, defaults intactos, sem claim de
  paridade.
- Negativos dos 3 ciclos: completo ciclo37 348/350 com
  regressao dev3/dev4 do typo (content/context); dev37
  baseline 6/10; dev38 baseline 10/10 nao discriminou;
  completo ciclo39 primeira medicao 378/380; parede do
  completo 205-321s processo unico sob throttling.

## Ciclo 40 (pre-registrado antes de medir, discriminante)
dev39 10 formas novas que discriminam generalizacao (negacao
tardia PT/EN apos a pergunta, sinonimos duracao/tempo de vida/
shelf life, quantidade de trechos, pasta de trabalho, lista
branca/allowlist, honesty), casos congelados neste commit.
Limiares: dev39 >=8/10; regressao direcionada dev38+dev39
>=18/20; testes runtime+workspace+structured+repair verdes;
externas0. Held-out nao remedido/ajustado. Sem push/merge,
defaults intactos, sem claim de paridade.

## Resultado ciclo 40 (stub local, externas 0) — PASSOU
- Baseline dev39 8/10 (no limiar, discriminou 2): duracao
  sem ttl, lista branca sem domains/allowed. Negacao
  tardia PT/EN, tempo de vida, shelf life, quantidade de
  trechos, pasta de trabalho e allowlist ja passavam.
- Mecanismos genericos: duracao/vencer/vencem/expiracao
  -> ttl; frase lista branca/allowlist/whitelist nomeia
  domains e branca -> allowed; pasta -> workspace;
  quantidade -> limit.
- Final dev39 10/10; regressao dev38+dev39 20/20
  (>=18/20); testes runtime+workspace+structured+repair
  49/49 via runner manual (stubs locais, socket bloqueado,
  nenhum download); externas0. Held-out nao
  remedido/ajustado, sem push/merge, defaults intactos,
  sem claim de paridade.

## Ciclo 41 (pre-registrado antes de medir, discriminante)
dev40 10 formas novas (typo de transposicao PT/EN, verbo
expiram, passiva, cleft, relativo EN de dominios, ordem
invertida passos/bytes maximos, 3-hop mesmo stem pesquisa,
recusa ceiling EN, honesty EN), casos congelados neste
commit. Limiares: dev40 >=8/10; regressao direcionada
dev39+dev40 >=18/20; testes runtime+workspace+structured+
repair verdes; externas0. Held-out nao remedido/ajustado.
Sem push/merge, defaults intactos, sem claim de paridade.

## Resultado ciclo 41 (stub local, externas 0) — PASSOU
- Baseline dev40 7/10 (abaixo do limiar >=8/10): typo de
  transposicao PT/EN sem stem, verbo expiram sem ttl.
  Passiva, cleft, relativo EN, ordem invertida, 3-hop
  mesmo stem, recusa ceiling e honesty ja passavam.
- Mecanismos genericos: transposicao adjacente unica
  (len>=7) de stem/conceito nomeia o dominio; delecao/
  insercao unica (len>=8) tambem, mantido prefixo>=6
  para substituicao (content/context, ciclo 37);
  paradigma expiram/expirando/expirou/vencendo/venceu
  -> ttl.
- Final dev40 10/10; regressao dev39+dev40 20/20
  (>=18/20); testes runtime+workspace+structured+repair
  49/49 via runner manual; externas0. Held-out nao
  remedido/ajustado, sem push/merge, defaults intactos,
  sem claim de paridade.

## Ciclo 42 (pre-registrado antes de medir, misto + amplo)
dev41 10 formas mistas novas combinando negacao tardia,
transposicao 3-hop, snippets/fragmentos no prompt, chave+
endereco base, status despublicada/abarrotado/confidencial,
recusa com transposicao, honesty com distrator; casos
congelados neste commit. Limiares: dev41 >=8/10; amplo
dev19-41 (230 casos, processo unico, max_steps=8, cache de
resposta desligado) >=219/230; parede <=300s; testes
runtime+workspace+structured+repair verdes; externas0.
Held-out nao remedido/ajustado. Sem push/merge, defaults
intactos, sem claim de paridade.
