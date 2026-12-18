# Auditoria ponta a ponta do corpus público-shadow de 5.995 docs — pré-registro (2026-12-18)

Escopo: auditar o corpus de `docs/PUBLIC_CONSENTED_CORPUS_SOURCE.md`
(Common Corpus pinado, bruto fora do repo) em proveniência/licença,
dedup, qualidade e pipeline shadow, e fechar a restrição nº 2 daquele
doc (porteira marcava `promotion_eligible: true` aritmético para
corpus público-shadow). **Sem promoção**: sem qrels/consultas julgadas
e sem corpus de uso real de Lucas (spec §1), promoção segue bloqueada
independentemente do resultado. Sem gasto, sem deploy, sem deletar/
mover nada, contribuição externa fechada, licença dupla intacta.

## Limiares pré-fixados (antes de rodar a auditoria; tudo ou reprova)

1. **Integridade**: manifesto local revalidado `pass`, 0 kill criteria;
   5.995/5.995 arquivos de documento com SHA-256 igual ao
   `content_sha256` do manifesto (pareamento por hash, sem ler para o
   relatório nenhum conteúdo); `token_count` e `shingle_hashes`
   recomputados do texto batem em 5.995/5.995.
2. **Proveniência/licença**: 2 shards locais com tamanho e SHA-256
   iguais aos pinados; toda fonte com `consent_basis=public-license`,
   origem https e ref não vazia; todo rótulo de `by_license` do
   agregado passa em `license_allowed` (todos os componentes).
   Limite honesto mantido: licença declarada na origem não é
   re-auditada documento a documento na fonte primária.
3. **Dedup**: duplicatas exatas 0 e quase-duplicatas (Jaccard de
   shingles >= 0,8) 0 no validador recomputado.
4. **Qualidade**: mediana >= 50 tokens, p10 >= 20, docs curtos 0%;
   revarredura de padrão de segredo/e-mail sobre o texto mantido
   encontra 0 documentos (contagem agregada apenas).
5. **Pipeline shadow**: indexar os 5.995 docs no `KnowledgeIndex`
   real (banco temporário fora do repo): arquivos indexados = 5.995,
   chunks >= 5.995; 20 consultas fixas pt/en/código retornam resultado
   não vazio em >= 18/20; latência p95 registrada (sem limiar de
   promoção — shadow não é evidência de qualidade sem qrels).
6. **Porteira endurecida**: manifesto ganha papel explícito
   `corpus_role` (`real-use` | `public-shadow`); ausente/inválido =
   fail-closed. `promotion_eligible` só com `pass` + não-sintético +
   `corpus_role=real-use`. Corpus público-shadow, sem papel ou
   sintético fica inelegível mesmo com evidência perfeita na
   `evidence_manifest/v1` (blocker nomeado). Intake local copia o
   papel da declaração; intake Common Corpus carimba `public-shadow`.
7. **Testes**: >= 10 testes novos passando; suítes
   consented/intake/common/evidence/audit verdes; ruff limpo nos
   arquivos tocados. Nenhum texto de documento, caminho local ou
   segredo no repo — só agregados e hashes.

## Resultado (2026-12-18, corpus local fora do repo)

`python -m aurix.evaluation.corpus_audit <corpus-local>` exit 0,
veredito **pass**, 10/10 checks verdadeiros:

- Integridade: 5.995 declarados = 5.995 arquivos; hash, token_count
  e shingles recomputados batem 5.995/5.995; 0 ilegíveis.
- Proveniência/licença: 2/2 shards com tamanho+SHA-256 pinados;
  43/43 fontes `public-license` com origem https e ref; 36 rótulos
  de licença cobrindo 5.995 docs, todos allowlisted (componente a
  componente). Cadeia de direitos na origem segue não re-auditada.
- Dedup/qualidade: exatas 0, quase-duplicatas 0; mediana 98, p10 57,
  curtos 0%; revarredura segredo/e-mail 0/0.
- Shadow: `KnowledgeIndex` indexou 5.995 arquivos / 6.681 chunks,
  0 pulados; 20/20 consultas fixas não vazias; mediana 565,6 ms,
  p95 661,3 ms (busca varre todos os chunks — gargalo de latência
  registrado, sem limiar de promoção; shadow sem qrels não mede
  qualidade de ranking).
- Porteira: manifesto antigo (sem `corpus_role`) agora valida
  `pass` estrutural com `corpus_role: undeclared` e
  `promotion_eligible: false`; público-shadow e papel inválido
  idem, com blocker `corpus-not-real-use` na evidence_manifest
  mesmo com evidência perfeita. Restrição nº 2 do doc anterior
  fechada. **Promoção segue bloqueada**: falta corpus de uso real
  de Lucas + consultas julgadas/qrels (spec §1-2, decisão dele).
- Testes: 16 novos em `tests/test_corpus_audit.py`; suítes
  consented/intake/common/evidence/audit verdes; ruff limpo nos
  arquivos tocados.
