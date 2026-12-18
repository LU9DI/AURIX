# Corpus real consentido >= 5.000 docs — validador executável e gate pré-registrado

Fatia nova registrada em **2026-12-18**, antes de existir qualquer
corpus real: torna executáveis as seções 2–4 e 7 de
`docs/REAL_CORPUS_PROMOTION_SPEC.md` (que continua sendo a spec;
este doc não a emenda). Código:
`aurix/evaluation/consented_corpus.py`; testes:
`tests/test_consented_corpus.py`.

**Estado honesto: não existe corpus real.** Nenhum documento foi
coletado, nenhum consentimento foi obtido, nenhuma medição foi
feita. Os testes usam fixtures **sintéticas rotuladas**
(`synthetic: true`, geradas no próprio teste) e provam só a
aritmética do validador/gate e os caminhos de recusa. Manifesto
sintético pode passar em tudo e continua
`promotion_eligible: false` — sintético nunca é evidência.

## Manifesto (metadados e hashes, sem conteúdo)

O manifesto validado carrega só metadados: por fonte
`consent_basis` ∈ {`owner`, `explicit-consent`, `public-license`,
`contract`}, `license_or_consent_ref`, `collected_at` e `origin`
(`local:maintainer-supplied` ou URL https sem credencial; licença
pública exige origem pública); por documento `id`, `source`,
`language`, `category`, `collected_at`, `content_sha256`,
`token_count` e `shingle_hashes` (hashes de 64 bits de 5-gramas de
tokens normalizados, helper `shingle_hashes()` no intake — dedup
aproximado sem publicar texto). Topo: `purpose` fixa
("retrieval promotion measurement only"), `controller`,
`rights_channel`, retenção, `exclusions` ⊇ {`sensitive`,
`minors`, `secrets`, `third-party-no-consent`}, `revocations`
(`doc_id`, `revoked_at`, `reason_code`) e a declaração obrigatória
`synthetic: true|false` (ausente/inválida = tratado como sintético,
fail-closed). Corpus bruto, consultas e qrels nunca entram no repo
(spec §3); o relatório do validador é agregado (contagens e shares,
sem ids/refs/conteúdo) e pode ser commitado.

Uso: `python -m aurix.evaluation.consented_corpus MANIFESTO.json`
imprime o relatório JSON; exit 0 = pass, 2 = recusado.

Limite: o validador confere o manifesto **declarado** (consentimento
por fonte, origem, revogações aplicadas, qualidade/diversidade/
dedup). Ele não prova que o consentimento existiu nem que os hashes
correspondem a documentos reais — essa conferência é o intake do
mantenedor, antes de declarar o manifesto.

## Limiares numéricos (pré-fixados, constantes no código)

| Critério | Limiar |
|---|---|
| Documentos distintos após dedup + revogação | **>= 5.000** |
| Fontes usadas / categorias | >= 3 / >= 4 |
| Maior share de fonte / de categoria | <= 70% / <= 60% |
| Diversidade efetiva exp(H) fonte / categoria | >= 2,0 / >= 2,5 |
| Mediana de tokens / p10 | >= 50 / >= 20 |
| Docs curtos (< 20 tokens) | <= 2% |
| Duplicatas exatas (mesmo `content_sha256`) | <= 1% dos declarados |
| Docs em par quase-duplicado (Jaccard de shingles >= 0,8) | <= 2% |
| Cobertura de `shingle_hashes` | >= 95% dos docs |
| Revogações / (declarados + revogados) | <= 10% |
| Retenção após decisão | 1–365 dias |

## Kill criteria (qualquer um = recusado, sem promoção)

Forma do manifesto/fonte/documento fora do esquema; `purpose`
diferente da declarada; controller/canal de direitos ausentes;
retenção fora de 1–365; exclusões incompletas; fonte sem base de
consentimento válida ou sem ref (exceto `owner`); origem inválida
ou licença pública com origem local; documento de fonte não
declarada ou com `consent_basis` divergente da fonte; documento
revogado ainda presente; revogação duplicada/malformada; conteúdo
`sensitive`/`minor` presente; id duplicado; hash malformado;
documento vazio; datas futuras/inválidas; e qualquer limiar da
tabela acima violado (códigos estáveis em `kill_criteria`, ex.:
`below-min-documents`, `revoked-still-present`,
`near-duplicate-share`, `source-concentration`). Nada entra "no
jeito" para completar tamanho: abaixo de 5.000 a conclusão é "sem
evidência para promover" (spec §2). Mudar limiar depois da coleta
começar exige emenda a este doc **antes** de medir, nunca depois de
ver resultado.

## Gate de promoção pré-registrado (fatia nova, spec §7 executável)

`consented_promotion_gate(report, evidence)`, registrado em
2026-12-18 antes de qualquer corpus/medição. Uma variante por
pré-registro. Todos exigidos:

1. Corpus `promotion_eligible` (validador pass **e** não sintético).
2. Dev >= 300 e held-out >= 600 consultas julgadas.
3. Variante dispara em >= 80 e falhas do baseline >= 100 no held-out.
4. Delta da métrica primária >= +0,02 absoluto vs baseline pareado.
5. IC95 (bootstrap pareado) com limite inferior > 0.
6. Sign test pareado unilateral p < 0,01.
7. Regressões <= 0,5% das passantes do baseline; variante
   `additive-rescue`: **zero**.
8. Não-disparos idênticos ao baseline em 100%.
9. Taxa de vazio não aumenta.
10. Latência p95 <= baseline +20% e < 80 ms/consulta.
11. Subgrupo pré-declarado com >= 50 consultas: delta >= -0,02.

Evidência ausente/malformada reprova o critério correspondente
(fail-closed). Passar produz **recomendação**, nunca promoção:
promoção segue exigindo relatório publicado + decisão explícita do
mantenedor nomeando a variante + PR separado com rollback
(spec §8). Default de ranking intocado por esta fatia.

## Licença (registro, sem LICENSE final)

Direção registrada: **licença dupla** — licença pública restritiva
+ licença comercial paga como alternativa. Nenhuma licença foi
aplicada ainda: não há arquivo `LICENSE`, a AGPL segue como
candidata provável para o lado público (decisão final ao fim, ver
README "Licensing status and sustainability"), e visibilidade
pública não concede permissão de copiar/modificar/redistribuir até
a licença final ser escolhida e adicionada. Este registro não cria
direito nem oferta comercial; termos, preços e a licença pública
final são decisão posterior do mantenedor.

## Intake local (pré-registro 2026-12-18, antes de implementar)

Gap: o validador confere o manifesto declarado, mas nada gerava o
manifesto a partir dos arquivos locais do mantenedor sem copiar
conteúdo — passo manual propenso a vazar texto/id e a divergir do
esquema. Ciclo: `aurix/evaluation/consented_intake.py` lê uma
declaração JSON local (fontes com base de consentimento + arquivos
por fonte com categoria/idioma) e emite só o manifesto
(hashes/shingles/contagem), nunca conteúdo nem caminho de arquivo;
ids determinísticos por hash de conteúdo+fonte.

Limiar pré-fixado (tudo ou reprova): >=12 testes novos passando;
manifesto sintético gerado de fixtures rotuladas passa na aritmética
do validador mas segue `promotion_eligible: false`; sentinela de
conteúdo e caminho ausentes do manifesto; recusa fail-closed de
symlink, não-UTF8, arquivo vazio, fonte sem ref (exceto owner),
base inválida, arquivo fora da raiz declarada e duplicata exata na
mesma fonte; testes existentes do validador sem regressão; ruff
limpo. Nenhum corpus real é criado ou alegado por este ciclo.

Resultado do ciclo (2026-12-18): implementado conforme o
pré-registro acima; 14 testes novos passando localmente (harness
manual, sem pytest no ambiente; CI é a verificação completa),
sentinela/caminho ausentes, recusas fail-closed cobertas e
manifesto sintético segue `promotion_eligible: false`. Veredito:
limiar atingido localmente, pendente CI verde no PR. Nenhum corpus
real existe ou é alegado.
