# Resumo completo aos 99% — 25/12/2026 23:14 America/Sao_Paulo

Regra aplicada: ao chegar a 99%, parar o trabalho e entregar resumo completo de tudo, inclusive Filtra.AI, com local exato do Kaggle e conta Google em uso, colocado no GitHub.

## Contas e locais exatos

- Kaggle em uso: conta `lu9di10`, notebook exato https://www.kaggle.com/code/lu9di10/hpsi-kaggle-v5
- Cota Kaggle `lu9di10`: verificada 25/12 21:41 BRT em 30h disponíveis de 30h, preservada; nenhuma GPU iniciada na corrida travada das 21:05.
- Kaggle antigo: https://www.kaggle.com/code/lu9di10/notebook51ad717c76
- Kaggle `dinodino10`: cota 00:00/30h cheia, mas sem verificação por telefone; não usar, não reaproveitar número, não contornar verificação. Rascunho: https://www.kaggle.com/code/dinodino10/notebook3530b3fde0/edit
- Conta Google principal em uso (Colab/Kaggle): `bostavacabosta@gmail.com`
- Conta Google reserva: `projetosaas1@gmail.com` — usar só uma por vez; reserva só se a principal falhar ou por ordem expressa.
- Colab principal: cota GPU esgotada, verificado 25/12 21:15 BRT, sem assinatura/unidades.
- Colab reserva `projetosaas1@gmail.com`: plano gratuito, 0 unidades, verificado 21:21 BRT.
- ModelScope: conta `lucasbessa99`, GPU Failed por volume, cota 26h40 intacta, CPU Stopped.
- GitHub: `LU9DI`; HPSI PR #195 https://github.com/LU9DI/.hpsi/pull/195 ; Aurix PR #219 https://github.com/LU9DI/AURIX/pull/219 — abertos, sem merge sem checks verdes.

## HPSI

- Gate congelado: compressão total ≥3,50× e ΔPPL ≤+5% por janela e agrupado. Velocidade mede-se separada, com painel TTFT/prefill/decode/latência/memória/energia por token.
- Qwen2.5-7B aprovado anteriormente: 3,878×, PPL agrupado +1,04%.
- Qwen2.5-14B método atual REPROVADO em corrida completa Colab 25/12 19:38 BRT: ΔPPL agrupado +33,55% (janelas +71,61/+62,37/+5,42/+8,30%), compressão total 2,9147×. Não repetir esse método.
- Direção adotada: HPSI Adaptive Precision / orçamento global de erro, seis mecanismos um por vez (diagnóstico, calibração/group, precisão adaptativa, correção residual, autotuning, cache/formato hierárquico), visão universal 14B→32B→70B→MoE→outra família, roadmap P0–P10, representar≠carregar≠executar, nenhum mecanismo no núcleo sem ganho medido no Qwen 14B.
- Pacotes locais/PR #195: adaptive-precision, seis-mecanismos, visao-universal, ataque-fracos, bits-mistos, tokens-velocidade. Sintéticos PASS não são gate. Balanced fecha 3,55× no papel; residual e cache ainda não provados.
- Próximo passo real: P0 diagnóstico por camada/projeção na triagem Kaggle otimizada (fatia→subconjunto→completo só encostando no gate, teto 600 min das 30h), paridade/protocolo primeiro, controlador só aloca com sensibilidade medida.
- Pendências: revogar tokens Modal colados no chat, trocar senha Google colada no chat, confirmar OAuth modelscope.ai de 22/12.

## Aurix

- Gate formal segue FAIL, held-out 600 trancado, meta 144/180 não alcançada legitimamente. Multiagente/AVIA/Forensic bloqueados.
- Corpus público inglês: 9.037.155 únicos, BM25 Recall@10 451/700 (64,4%); camada de curtos combinada 12.968.217, cobertura 74,7%→95,6%, rerank 472/700; ataque aos fracos PASS da rodada pública 526/700 (75,1%), HotpotQA 278/300, DBpedia 144/200, Arguana 104/200. Isso não é o gate formal em português.
- Decisão estrutural: não reescrever; correção mínima orientada por bloqueios — proveniência R99/R101 (VERIFIED/MISSING/MISMATCH, evidence_manifest/v1 byte a byte, não reconstruir ausente), validação PT em lote selado novo sem tocar held-out 600, sandbox real com isolamento demonstrado, só depois gate formal integrado.
- PR #219 aberto com corpus/curtos/ataque aos fracos.
- Próximo: inventário R99/R101, rerank/gating padrão, estudante destilado com qrels de treino, Wikipedia EN quando download fechar/verificar, perguntas humanas consentidas/LGPD e qrels selados.

## Zion

- Canary 0/72h NO-GO, crédito 0h. Mortes em 4h55 pelo fim da janela GitHub Actions com estado só em memória; correção checkpoint/ledger testada 26/26 sem religar.
- Exposição estimada 1,13–1,36% acima do teto de 1%; premissas reais não medidas.
- AWS encerrada/post-closure, US$100 presos até 23/06/2027, US$0 devido. Não criar segunda conta.
- Próximo: alternativa CPU sem cartão para 4º domínio, premissas+pior caso <1% e GO antes de soak 72h.

## AEGIS

- Sem prova WAN real, sem claim WAN/95%/privacidade/ZK. Validador pronto para 3 hops×30/30.
- Bloqueios: Android Termux cryptography 48.0.1 < ≥50, Render sem UDP, TURN key não registrada, topologia Render disputada.
- Próximo: prova em 3 redes reais distintas, TURN no cofre direto, decidir relaxar delay.

## Filtra.AI (resumo, escopo da outra aba)

- Produção relatada saudável; WhatsApp oficial do Dot no ar, motor níveis 0–4, planos sem Ultra+, PayPal+Pix, Stripe desligada por ordem.
- Função central: nota 1–3 vê botão Google com aviso neutro oferecendo ajuda WhatsApp opcional; nota 4–5 direto Google Reviews.
- App Meta ainda não publicado e empresa não verificada: cliente real ainda não conecta.
- SEO: Índice removido do GSC e do código PR #367 (410 em /indice/*), faltando republicar Workers, purge de cache /indice/* e reenviar sitemap-index.xml limpo. PR #366 cache também aguardando republicar Workers.
- GSC 17–23/12: 0 cliques/70 impressões/posição 23,3; indexação 20/12: 36.116 indexadas, 126.348 não indexadas. Teste de títulos medir 15/01/2027.
- Backup real pendente: provedor externo do banco não identificado, liberar allowlist dele; nenhum backup validado ainda.
- Alibaba AI Catalyst aplicado 24/12, pré-receita sem cliente pagante, resposta 4–5 dias úteis, faixa realista US$1.000, sem protocolo.
- Conta Facebook associada bloqueada 23/12, desbloqueio pendente. Incidente Render filtra-ia-api resolvido (hibernação Free); filtra-indice recuperação não confirmada.
- E-mail comercial: founder@filtraai.com; agente ChatGPT https://chatgpt.com/b/filtra-ai

## Fiscal/Tax, lote, PC, nuvens

- Fiscal: hardening/MEI/Postgres/IRPF mergeados, Render desligado, nome/domínio/marca não fechados; ativação aguardando decisão.
- Lote Villa Verde Goiânia Quadra 10M Lote 15: ainda no nome de Maria no cadastro Provenda, quitado sem escritura, precisa cessão de direitos; rascunho para Gabriel pronto e não enviado; faltam nome completo de Maria, ano da venda e comprador.
- PC: mover C→D pendente inventário somente leitura; SSH não conectou.
- Nuvens startups: Microsoft US$200 Azure para resgate mas conta parada no pagamento; GCP parado verificação/retenção rejeitada; Cloudflare iniciado sem envio confirmado; sem retenção alta nem cobrança surpresa.

## Estado ao parar

- Trabalho parado aos 99% por ordem. Aurix e HPSI eram as linhas ativas em paralelo; Zion/AEGIS parados aguardando rota/janela.
- Nenhum gate novo aprovado nesta noite. Avanços reais: Aurix corpus público 526/700 na rodada pública; HPSI diagnóstico de reprovação fechado e arquitetura adaptativa especificada, sem queimar cota Kaggle.
