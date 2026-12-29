# Conclusão da pesquisa — JEPA/HPSI shadow no Aurix

Pesquisa com Deep Research do Gemini em 20/12/2026 (112 fontes), conferida antes de aplicar.

## Veredito

Faz sentido, mas invertendo a aposta: primeiro BM25 com metadados, depois embedding estático de 16–32M em shadow, e só então encoder de 109M quantizado se houver sinal semântico. JEPA/SIGReg é objetivo de treino, não inferência, e segue preprint sem prova em recuperação de código com RSS ≤ 0,4 GiB.

Aplicável sem desviar dos objetivos se ficar como shadow de indexação e roteamento, sem autoridade funcional e depois da fila atual. Desvia se virar núcleo, substituir BM25 e assinaturas exatas, ou consumir a rodada dos 59. O objetivo do Aurix continua inteligência local verificável; encoder só propõe candidatos, quem decide segue determinístico.

## Desenho mínimo honesto

- Fase 0: BM25 sobre campos simbólicos/textuais indexados, gating exato para identificadores.
- Fase 1: embedding estático 16–32M em shadow isolado; encoder ~109M só com sinal, ORT INT8 per_channel, Gather FP32, B=1, L ≤ 512, vetores 256d quantizados.
- Fase 2: JEPA/SIGReg só offline, se o `.hpsi` expuser duas vistas simbólicas genuinamente complementares sem reconstrução; comparar InfoNCE, VICReg e SIGReg no mesmo backbone, ≥3 sementes.
- Corte: ganho real sobre BM25 + estático, zero regressão em identificadores, RSS de pico ≤ 0,4 GiB com folga, zero divergência nas saídas do Aurix.
