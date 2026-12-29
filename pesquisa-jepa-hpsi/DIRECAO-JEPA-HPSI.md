# Direção registrada — JEPA/encoder sobre .hpsi (braço shadow futuro)

Registrado em 20/12/2026 a pedido do usuário. **Não misturar com a validação atual.**

## Tese

Um encoder tipo JEPA rodando sobre `.hpsi`, com acesso indexado e zero reconstrução completa do tensor, cabe ao lado do núcleo determinístico em CPU. A ideia de *good views* (pares independentes em vez de texto contíguo) entra já no desenho de dados; o encoder comprimido é só futuro braço shadow de indexação/roteamento.

## Disciplina experimental (ordem de execução)

1. **Agora — congelar e fechar a fila pendente.** Nenhuma peça de JEPA/encoder na mesma rodada da AZTI-20, da auditoria dos n=35 (delta = -0,0857) ou da passada cega única sobre o pool atual (78 top-level / 59 aceitos a 93,7%). Limiar congelado, logs separados, decisão binária, RSS ≤ 0,4 GiB.
2. **Depois — dois experimentos shadow separados, 1 variável por vez:**
   - **Experimento A (good views simbólicas):** só a mudança na formação de pares/triangulação no grafo, sem rede neural nova. Medir precisão na detecção de duplicatas/contradições contra a baseline atual.
   - **Experimento B (encoder 109M comprimido em shadow):** só inference, zero autoridade funcional, worker isolado com Job Object, conjunto congelado de pares equivalentes ("WIT interno" de texto/código, sem viés oculto de legendas visuais).

## Critérios de corte objetivos

- Recall@10 e taxa de falso positivo contra BM25 e assinaturas bitwise, com IC95 pareado.
- Separar tempo de arranque (carga de `.hpsi`/mmap) de latência por job.
- RSS de pico ≤ 0,4 GiB, medido separado da RAM livre do host.
- Zero órfãos.
- Validação de sensibilidade (não cair em fragilidade equivalente à do SIGReg no paper).

## Limites

- Preprint não revisado não substitui o núcleo determinístico nem o conhecimento externo do Aurix.
- Encoder em shadow não tem autoridade funcional: indexação/roteamento apenas, até passar nos critérios acima em rodada própria.
- Nada desta direção entra na rodada atual do Aurix (pool framework, critério 59/0) nem na corrida do gate HPSI 14B no Kaggle.
