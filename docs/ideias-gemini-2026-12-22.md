# Ideias Gemini — 2026-12-22 (registro, sem promoção)

Fonte: propostas do Gemini trazidas por Lucas em 2026-12-22. Registro para não perder; nada aqui está provado nem promovido. Testes locais citados são screening/diagnóstico, não validação final.

## Diagnóstico que fecha questão
- Oracle 32/60: gargalo é recall de estágio-1. Reranker perfeito sobre o pool atual teto 53%.
- Parar de tunar árbitro/reranker/expansão sobre esse pool (2-hop 14/60 amplifica erro).
- Classificação dos misses (bateria 21, 28 fora da união): cross-lingual 0/28, recorte/identificador 16/28, paráfrase conceitual pura 12/28. Rank mediano alvo ~300 BM25 / ~350 encoder.
- Sub-queries na entrada: oracle screening 32→47/60 (glossário escrito pós-misses = otimista; exige bateria fresca, glossário congelado, top-10 real e split cego).

## Escada honesta
1. Recall estágio-1: oracle 32/60 → ≥48/60 (80%) paráfrases/PT↔EN antes de reranker.
2. Agente: AZTI-20 (161 execuções, 0 violações deadline, 100% fail-closed) + ponta-a-ponta pesquisa com citação real e abstenção sem evidência.
3. Roteamento híbrido/escalada: núcleo determinístico rápido + regra de baixa confiança/cobertura lexical para camada neural maior (.hpsi ou externo com teto de custo).
4. Régua externa: corte cego MIRACL/BEIR + tarefas reais vs baseline forte LLM+busca.

## Trava 0,4 GiB — escopo corrigido
Vale só para núcleo determinístico rápido (lookup/cache/contenção), não camada semântica completa.

## Sprint destravamento (ponte, não destino)
- Densa: bi-encoder multilingual forte (bge-m3 / multilingual-e5-large) fora do núcleo, 5.848 docs, 60 paráfrases + held-out 600 sem tuning; recall@10/@50, MRR@10, oracle união BM25F+denso; gate recall@50 ≥85% (51/60).
- Híbrida: BM25F fast-path known-item, escalar p/ união + cross-encoder multilingual (bge-reranker-v2-m3) sinal fraco; MRR/NDCG, taxa escalada, p50/p95, RSS.
- Agente/régua: AZTI-20 + MIRACL PT/EN ou BEIR cego vs BM25 e denso forte.
- Regras: zero tuning held-out, zero proxy como métrica real, evidence_manifest/v1 (hashes, dirty=false, números brutos).
- Modelo aberto é régua/ponte temporária e alvo p/ encoder próprio (.hpsi) empatar com fração memória/custo — não destino (RAG genérico não diferencia).

## Diferencial a preservar
ContentIndex, SemanticCache, PrivacySanitizer, instruction_guard, host_contract, acl Ed25519+ML-DSA-65; roteamento plugável custo zero no fácil (BM25F MRR 0,99–1,00 ~0,005 ms); AZTI-19/20, qrels selados, evidence_manifest/v1.
- Promover camada semântica doc→código: PR #201 JEPA/SIGReg/.hpsi e PR #19 hoje só documentação; plugar backend aberto como canal paralelo, trocar motor depois.
- Cortar peso morto padrão: WAND/Block-Max nessa escala, quorum_search, 2-hop pool lexical fraco desligados.

## P3 — Índice estrutural hierárquico
Título → seção → bloco com ponteiro pai + multi-sub-queries; escalada semântica só déficit conceitual (12/28). Gate proposto: MRR held-out ≥0,99, conversão real ≥40/60 paráfrases top-10, derrubar maioria dos 16 recorte sem cair held-out 600. Testar overlap chunks título/seção preservados.

## P4 — sketch32 + H2O memória de sessão (HPSI+AURIX)
sketch32 (recall 0,995, 8,2×) + recentes/H2O (ΔNLL +0,019): contexto quente exato, frio indexado. Teste replay tarefa longa acerto/tempo vs contexto cheio, múltiplos segmentos, sem perder fatos exatos antigos.

## Alavancas recall inicial (dentro/fora núcleo)
Ponte bilíngue/glossário estático (<5 MB, <1 ms — mas 0 cross-lingual, não priorizar), pool mais largo top-50/100, embedding estático multilingual (Model2Vec atual inglês 8/30), múltiplas sub-queries entrada (alto IDF, sem stopwords, sinônimo/tradução) com união.

## Atualização 2026-12-22 — hierárquico, superados e falsificação
- Índice hierárquico completo: título → seção → bloco, com ponteiro para pai **e irmãos**.
- **Superado:** chunking cego (flat blind chunking).
- Trava de 0,4 GiB CPU-only vale **só** para o núcleo determinístico rápido, não para a camada semântica completa.
- **Falsificação 2026-12-22:** multi-sub-queries (47/60 screening) NÃO replicaram no split cego (oracle +1, top-10 empatou em 9/60) — heurística de sub-query descartada, parar de tunar. Teste sketch também deu FAIL, fora da fila.
- Atacar erros com índice hierárquico + camada semântica real.
