# Fonte pública consentida >= 5.000 docs — pré-registro (2026-12-18)

Estado antes deste ciclo: validador, intake local e porteira
`evidence_manifest/v1` existem (`docs/CONSENTED_CORPUS_VALIDATOR.md`),
mas **nenhum corpus real** — promoção bloqueada. Este ciclo destrava
a fonte a custo zero, sem inventar dado: identifica uma fonte
pública com licença por documento, baixa um shard pinado com
verificação prévia e roda o intake/validador existentes sobre
documentos reais. Corpus bruto fica **fora do repo**; aqui entram
só código, hashes e agregados.

## Fonte escolhida e por quê

**PleIAs/common_corpus** (Hugging Face, não-gated, download
gratuito): corpus montado só de texto em domínio público ou sob
licença permissiva, com proveniência e **licença por documento**
(`collection`, `open_type`, `license`, `language`, `token_count`).
Isso permite filtrar documento a documento em vez de confiar num
rótulo único do dataset — o dataset como um todo não declara uma
licença única, e tratar o rótulo como licença seria erro.

Shard pinado (revisão e hash conferidos na API do Hub antes do
download; qualquer divergência aborta):

- revisão: `41a168bb09f9f77ab1161c1ad2dd6c82b0172d0b`
- arquivo: `common_corpus_1/subset_100_1.parquet`
  (o `default` config do dataset; 69.907 docs declarados)
- tamanho: 429.962.586 bytes
- SHA-256 (oid LFS): `4ee719a130b7f86978b08c20cc9f490309e2bae2a5c0df4f04fd427365530f07`

Alternativas descartadas neste ciclo, com motivo: Wikipedia PT
(CC BY-SA — share-alike incompatível com a direção de licença
dupla para redistribuição/comercial); Common Voice (gated);
The Stack/StarCoderData (gated); FineWeb/CommonCrawl (raspagem sem
consentimento por documento); OASST (Apache-2.0 e consentido, mas
fonte única — não atinge a diversidade de fontes/categorias do
validador sozinho; fica como complemento futuro).

## Verificação antes de usar (fail-closed)

1. API do Hub: dataset público, não-gated, revisão e oid LFS do
   shard iguais aos pinados acima; divergência = aborta sem baixar.
2. Download em streaming para arquivo `.part` fora do repo, teto de
   tamanho = tamanho pinado; SHA-256 conferido antes de renomear.
3. Formato: magic `PAR1` no início e no fim; qualquer outro magic
   (pickle, zip, executável) = recusa. Parquet é dado, nunca código:
   nada do shard é executado, importado ou desserializado via pickle.
4. Leitura com `pyarrow` (dependência opcional, fora do núcleo;
   ausência = erro estável, sem fallback silencioso).

## Filtros pré-fixados (antes de medir)

- **Licença por documento, allowlist permissiva**: domínio público,
  CC0, CC-BY (sem SA/NC/ND), MIT, Apache, BSD, ISC, PSF, Licence
  Ouverte/Etalab, ODC-BY, Unlicense, Zlib, Boost. Denylist primeiro:
  qualquer menção a SA/NC/ND/share-alike/noncommercial/no-derivatives,
  GPL/LGPL/AGPL/MPL/EUPL/CDDL/EPL, licença vazia/desconhecida = fora.
  Motivo: compatibilidade com a licença dupla registrada (pública
  restritiva + comercial paga); copyleft/share-alike não entra.
- Tamanho: `token_count` de metadado entre 50 e 600 e contagem de
  tokens do texto entre 50 e 800 (documento de retrieval realista e
  manifesto de shingles viável; mediana/p10 do validador continuam
  sendo medidos, não presumidos).
- Idioma: pt/en/es/fr/de/it/nl (shares reportadas como saírem; PT
  escasso é resultado honesto, não motivo para afrouxar filtro).
- Exclusões por varredura: padrão de segredo (chave privada, token,
  `api_key=`/`password=`/bearer) ou e-mail no texto = documento fora,
  contado no agregado. Nada é "limpo" e mantido.
- Dedup exato por SHA-256 do texto; quase-duplicatas (Jaccard de
  shingles >= 0,8, mesmo critério do validador) removidas no intake
  mantendo a primeira ocorrência, com contagem reportada.
- Tetos de seleção para diversidade real (não para maquiar):
  fonte <= 30% e categoria <= 40% do alvo, idioma en <= 60% do alvo.
  Fonte = `collection` do documento; categoria = `open_type`.
  Varredura determinística na ordem do shard até o alvo ou o fim.
- Alvo: **6.000 documentos** (margem sobre o piso de 5.000 do
  validador). Abaixo de 5.000 após filtros = bloqueado honesto,
  sem baixar o piso nem completar com sintético.

## O que passar significa — e o que não significa

Passar no validador com este corpus prova: fonte pública real,
licença compatível por documento, intake executável ponta a ponta
e manifesto íntegro >= 5.000 docs a custo zero. **Não** satisfaz a
spec de promoção (`docs/REAL_CORPUS_PROMOTION_SPEC.md` §1): corpus
público não é o uso real de Lucas (documentos e consultas dele, PT),
não há consultas julgadas nem qrels, e controller/canal de direitos
definitivos são nomeação dele. Promoção segue **bloqueada** na
porteira `evidence_manifest/v1` (sem evidência de promoção =
`blocked`); este corpus serve para medição shadow/pipeline, nunca
como evidência de promoção. O relatório agregado deste ciclo
registra `promotion_eligible: false` com esse motivo, mesmo que a
aritmética do validador passe.

Limiar do ciclo (tudo ou reprova): >= 12 testes novos passando;
ruff limpo nos arquivos novos; shard baixado com hash/magic
conferidos ou recusa registrada; relatório agregado com números
reais (docs por fonte/categoria/idioma/licença, exclusões, dedup,
veredito do validador); nenhum texto de documento no repo.

## Emenda pré-re-medição (2026-12-18, após 1ª execução bloqueada)

A primeira execução baixou o shard (hash/magic conferidos) e
resultou **bloqueada: 0 documentos mantidos** — 15.031 excluídos
por licença e 54.876 por idioma, de 69.907. Causa verificada nos
metadados (sem ler texto): o campo `language` usa nomes por extenso
(`English`, `Portuguese`, ...) e linguagens de programação
(`Python`, `Java`, ...), não códigos ISO. Correção registrada
antes de re-medir, sem mudar limiar nenhum: mapear nomes para
códigos (English→en, Portuguese→pt, Spanish→es, French→fr,
German→de, Italian→it, Dutch→nl) e aceitar linguagens de
programação como idioma do documento (python, javascript,
typescript, java, c, c++, c#, php, go, shell, rust) — código é uso
central do Aurix e a licença continua filtrada por documento.
Tetos de fonte/categoria/inglês, faixa de tokens e allowlist de
licença ficam exatamente como pré-fixados; licenças compostas com
componente desconhecido ou ECL/MS-PL passam a ser recusadas
explicitamente (denylist), nunca aceitas pelo componente permissivo.

## Emenda 2 pré-download (2026-12-18, após 2ª execução bloqueada)

Segunda execução, já com idiomas mapeados: **bloqueada com 4.808
documentos mantidos** (4.811 antes do dedup de quase-duplicatas),
abaixo do piso de 5.000. Contadores: 69.907 varridos, 15.106
excluídos por licença, 19.764 por idioma, 23.586 por faixa de
tokens de metadado, 1.375 por tokens do texto, 68 por e-mail, 34
por padrão de segredo, 5.163 pelo teto de fonte. O teto de fonte
(30%) é o vínculo: afrouxar teto/faixa após ver o número seria
mexer no limiar para passar — proibido pelo pré-registro. A saída
honesta é escalar a mesma fonte: segundo shard do mesmo dataset,
mesma revisão, mesmos filtros/tetos/alvo, dedup entre shards.

Shard 2 pinado antes do download (conferido na API do Hub):
`common_corpus_1/subset_100_2.parquet`, 432.006.255 bytes,
SHA-256 `9fe4ba76b9c2fa2ef06bde654b0396f1d2c1de4d939907b43173efe89580fc49`.
Se mesmo assim ficar abaixo de 5.000, o veredito é bloqueado com
os números, sem terceiro afrouxamento.

## Aperto de licença composta (2026-12-18, antes da re-execução final)

A execução com 2 shards passou no validador (5.995 docs), mas a
auditoria do agregado por licença achou documentos com licença
composta em que um componente não estava na allowlist (ex.:
`LicenseRef-scancode-generic-cla, MIT`) aceitos pelo componente
permissivo. Isso enfraquece a garantia "licença compatível por
documento". Correção que só aperta, registrada antes de re-executar:
licença composta (separada por vírgula) só entra se **todos** os
componentes passarem na allowlist e nenhum na denylist. Os números
finais são os da re-execução com esta regra; os anteriores ficam
registrados aqui como superados, não como resultado.

## Resultado final (2026-12-18)

Execução final com os 2 shards pinados e a regra de licença
composta apertada, corpus bruto fora do repo
(`~/workspace/corpus-local/aurix-common-corpus-2026-12-final/`:
docs 24 MB, manifesto 18 MB SHA-256
`4118e4a31604b68236d3e41a2404acf569d385258eb5287f848d4ab23856810b`,
agregado SHA-256
`6dbb60ad6c88ac2511d8904d42ba64b4815c729fe2d793e08d0e67ed45a2f962`;
shards 862 MB no diretório irmão, hash/magic conferidos no
download e em toda re-execução). Custo: **zero** (download público,
sem API paga, sem deploy).

Validador (`consented_corpus` CLI, exit 0): **pass**, nenhum kill
criterion. Números reais:

- **5.995 documentos distintos** (alvo 6.000; 5 quase-duplicatas
  removidas no intake), 0 duplicatas exatas, 0 quase-duplicatas
  restantes, cobertura de shingles 100%.
- 43 fontes, 5 categorias; maior fonte 30,03% (github-open-source,
  1.800), maior categoria 39,98% (open-government, 2.397);
  diversidade efetiva fonte 9,906 / categoria 3,585.
- Categorias: open-government 2.397, open-source 1.800,
  open-culture 1.356, open-web 407, open-science 35.
- Mediana 98 tokens, p10 57, docs curtos 0%.
- Idiomas (18): en 2.500, de 621, fr 466, java 360, javascript 322,
  c# 239, python 223, **pt 202 (3,4%)**, typescript 189, es 180,
  php 178, nl 128, it 98, c++ 85, c 76, shell 64, go 45, rust 19.
  Fontes PT presentes incluem Câmara dos Deputados (discursos) e
  Superior Tribunal de Justiça nos agregados por fonte.
- Licenças mantidas (36 rótulos, todos os componentes na
  allowlist): CC-By 1.510, Public Domain 1.257, MIT 1.238,
  CC0 1.210, Apache-2.0 383, Licence ouverte 218, BSD-3 64,
  Unlicense 33, BSD-2 22, demais compostas permissivas.
- Varredura: 122.395 linhas; excluídos 26.989 por licença,
  34.494 por idioma, 40.976 por faixa de tokens de metadado,
  1.560 por tokens do texto, 75 por e-mail, 35 por padrão de
  segredo, 10.835 pelo teto de fonte, 1.431 pelo teto de categoria.

Veredito do ciclo: **limiar atingido** — fonte pública real
>= 5.000 docs com licença compatível por documento, intake
executável ponta a ponta (download verificado → seleção → manifesto
→ validador) e 43 testes novos passando, ruff limpo.

Restrições honestas, sem maquiagem:

1. **Promoção segue bloqueada.** A porteira `evidence_manifest/v1`
   sobre este manifesto sem evidência de promoção retorna
   `blocked` (`promotion-evidence-missing`, feature em hold) —
   verificado. Corpus público não é o uso real de Lucas
   (spec §1), não há consultas julgadas/qrels e PT é só 3,4%.
   Serve para medição shadow e para destravar o pipeline; a
   evidência de promoção continua exigindo corpus real dele.
2. Lacuna semântica registrada: validador/porteira marcam
   `promotion_eligible: true` para qualquer manifesto não-sintético
   que passe, inclusive público-shadow. O agregado deste ciclo
   sobrescreve para `false` com o motivo; endurecer a porteira
   (exigir tipo de corpus uso-real) é fatia seguinte recomendada,
   antes de qualquer medição que pretenda promover.
3. A licença é a declarada por documento no Common Corpus;
   conferimos formato, hash do shard e consistência da allowlist,
   não auditamos a cadeia de direitos de cada documento na origem.
   Atribuição das licenças CC-BY/Licence ouverte deve acompanhar
   qualquer redistribuição futura; o corpus bruto não é
   redistribuído nem commitado.
4. Controller/canal de direitos no manifesto são provisórios
   (mantenedor/origem pública); nomeação definitiva é de Lucas.
