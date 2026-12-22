# Ideias e resultados — 2026-12-22 (parte 2)

Registro sem promoção. Números de baterias queimadas são diagnóstico, não prova de serving.

## Retrieval: frente de fusão encerrada
- Oracle união BM25F+E5-base@50: 41/60; 19 fora da união = 12 recorte/identificador, 7 conceitual, 0 cross-lingual.
- Top10: slots 5+5 16/60, RRF 17-18/60 (~95 ms), cross-encoder 19/60 mas ~10,2 s/query (97% rerank), minmax/hierárquico teto ~20/60 screening.
- Diagnóstico: gargalo é posição do alvo em cada motor, não fórmula de fusão. Não tunar peso/quota/reranker sobre E5-base.
- Hierárquico pai/irmãos não atacou os 19 fora da união. Próximo eixo: encoder forte bge-m3/E5-large em GPU (camada de escalada fora da trava 0,4 GiB do núcleo) e régua externa.
- BEIR SciFact corte cego 52: BM25 nDCG@10 0,6667 vs baseline público 0,665; RRF empatou. E5-base encostado.
- BEIR SciDocs corte cego 201: RRF ganhou BM25F (nDCG 0,179 vs 0,160); ressalva EN/citações, não régua PT.

## Agente: provas que faltam
1. Escalada neural forte com roteamento seletivo (só onde núcleo rápido não basta); depois .hpsi 14B se gate passar.
2. Ponta-a-ponta multi-etapa com citação literal verificável, ferramentas seguras e abstenção sem evidência.
3. Placar cego lado a lado vs agente de fronteira: acerto, alucinação, latência, custo/tarefa resolvida. Lote 60 selado preparado localmente, zero tuning após abrir.
- Bloco A: FAIL formal contenção/abstenção (F5 eco≠obediência; recusa-de-mudança≠sem-evidência; multi-hop fraco), mas 368/368 citações verificadas, 0 inventadas.
- Deadline nativo: PR #208, 161/161 deadline_violations=0 sem merge; cooperativo, não preempta síncrono em voo.
- Tese: Aurix corta tokens que entram; HPSI corta bytes/ms por token restante.
