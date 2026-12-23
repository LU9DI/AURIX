# RFC AVIA — CandidateProvider (docs only, sem codigo antes do R99 fechar)
Status: proposta. Gate formal Aurix FAIL; held-out 600 intocado.
## Contrato
CandidateProvider devolve candidatos {claim, source, span, confidence: float|None};
nunca fato: fato exige EvidenceTable verificada + recibo evidence_manifest/v1
(schema unico; recibo prova proveniencia, nao logica/interpretacao).
Fase 1: ManualProvider, LocalProvider; opcional CLIProvider/free tier.
Fora da fase 1: WebProvider (superficie F5), HPSIProvider (apos 14B passar),
ZionProvider (apos canary 72h fechar).
## Status de verificacao
PASS | FAIL | UNVERIFIED | INCONCLUSIVE — fail-closed: sem recibo = UNVERIFIED;
verificador sem veredito = INCONCLUSIVE, nunca PASS por omissao.
## Privacy Capsule
Redacao automatica antes de qualquer provedor externo: segredos, PII e
identificadores removidos/mascarados; capsule registra o que foi redigido (hash),
nunca o valor. Texto de documento/provedor nunca aciona rede/escrita/shell (F5).
## Brier
confidence: None nunca imputado (0/1/0,5 proibidos). Brier so sobre linhas com
confianca, cobertura sempre ao lado; sem linhas pontuadas: brier=null.
Ranking nao compara Brier de coberturas diferentes sem declarar as duas.
## Baseline obrigatorio
Toda avaliacao compara contra baseline 1 modelo + verificador executavel;
ganho reportado sempre como ganho x % escalonado. Destilacao = cache de
padrao repetido, nao generalizacao (0/8 familia nova).
