# Dossiê de viabilidade — adotar ACL/DTN padrão no Aurix

Data: 2026-12-14. Escopo: investigação + experimentos locais E1–E5.
Core e gates existentes intocados; nenhum protocolo próprio novo;
nenhum download feito (ION-DTN **não** foi baixado nem executado);
sem credencial/dado privado; AGPL não aplicada.

## Veredito

**Viável e recomendado adotar o padrão, não inventar protocolo:**
BPv7 (RFC 9171) como transporte store-carry-forward, BPSec
(RFC 9172) + contextos padrão (RFC 9173) para integridade/
confidencialidade, TCPCLv4 (RFC 9174) onde há TCP, DTNMA
(RFC 9675, Informational) como referência de gestão assíncrona, e
BTPU (draft-ietf-dtn-btpu, ainda Internet-Draft) apenas como
referência para o canal unidirecional. O ACL atual do Aurix é um
modelo de aplicação/fronteira de segurança útil, mas **não é
BPv7**: formato JSON próprio, sem CBOR, sem EID, sem fragmentação,
sem CLA, sem interoperabilidade. Ele deve virar a camada de
aplicação acima de um BPA (Bundle Protocol Agent) externo em
processo isolado, não o protocolo de fio.

E1/E3/E4/E5 passaram nos limiares pré-fixados; **E2 reprovou em
um ponto** na rodada original (ver abaixo) e foi **corrigido e
revalidado** em ciclo próprio pré-registrado
(`research/acl_tampered_id_cycle.py`,
`results-acl-tampered-id-2026-12-14.json`): integridade/
proveniência antes de deduplicar — adulterado com id já aplicado
10/10 rejeitado (0 duplicada, 0 aplicado), 8 variantes ×10
rejeitadas com original/cérebro preservados, cópia exata segue
duplicada, replay expirado classifica expirada, veneno em id novo
não bloqueia legítimo posterior, cópia atestada promove registro
verificada 10/10 e restart do host preserva 48/48 rejeitando
adulterado pós-restart. O JSON original do E2 fica como evidência
histórica da reprovação. Isso não bloqueia a adoção do padrão;
limites vivos de armazenamento seguem pendentes.

## Anterioridade (prior art)

DTN não é ideia nova nem do Aurix:

- 1998: Interplanetary Networking Special Interest Group (IPNSIG),
  origem na Internet Interplanetária (Cerf/NASA-JPL).
- 2002–2003: Kevin Fall adapta para redes terrestres e cunha
  "delay-tolerant networking".
- 2007: RFC 4838 (arquitetura DTN) e RFC 5050 (Bundle Protocol
  v6, experimental, DTNRG/IRTF).
- 2008: RFC 5326 (LTP); 2008–2009: DINET valida DTN em voo
  (Deep Impact/EPOXI).
- 2015: CCSDS 734.2-B-1, perfil espacial do BP.
- 2022-01: RFC 9171 (BPv7, Standards Track), RFC 9172 (BPSec),
  RFC 9173 (contextos BPSec BIB-HMAC-SHA2/BCB-AES-GCM),
  RFC 9174 (TCPCLv4). BPv7 não interoperável com BPv6.
- 2024-11: RFC 9675 (DTNMA, Informational): gestão sem presumir
  query-response, inclusive sobre enlaces unidirecionais.
- 2024: PACE, primeira missão NASA Classe-B com DTN operacional;
  HDTN demonstrou BPv7+BPSec em enlace espacial de alta taxa.
- 2026: draft-ietf-dtn-btpu (WG DTN, Standards Track pretendido;
  -05 em 2026-10-15): transferência unidirecional de objetos
  grandes/bundles sobre enlace de quadros não confiável, sem IP,
  sem ack — repetição e multiplexação por prioridade contra
  head-of-line blocking. **Draft não é RFC**: pode mudar; tratar
  como referência, não como dependência congelada.
- Implementações existentes: ION (NASA-JPL, C, MIT, ISS/missões),
  HDTN e DTNME (NASA), µD3TN (embarcado), dtn7-rs, Hardy (Rust,
  Apache-2.0, interop testada contra 7 implementações), ESA BP,
  NASA cFS BPNode. Reimplementar BPA do zero competiria com
  ~25 anos de anterioridade sem ganho demonstrado.

Fontes: RFC 9171 <https://ftp.funet.fi/rfc/rfc9171.html>;
RFC 9172 <https://ftp.ripe.net/rfc/rfc9172.html>;
RFC 9675 <https://www.rfc-editor.org/rfc/rfc9675.json>;
BTPU <https://datatracker.ietf.org/doc/draft-ietf-dtn-btpu/03/>;
ION <https://github.com/nasa-jpl/ION-DTN>.

## O que o padrão resolve / não resolve

Resolve: store-carry-forward com contatos intermitentes,
custódia/roteamento por plano de contato, lifetime/hop-count,
fragmentação, EIDs (`dtn:`/`ipn:`), CLAs heterogêneas
(TCP/UDP/LTP/arquivo/serial), segurança por bundle entre fonte e
aceitante de segurança (BIB/BCB), gestão assíncrona (DTNMA).

Não resolve sozinho: confiança na fonte do conteúdo (quem pode
publicar o quê no índice Aurix), revogação offline rápida,
anti-spam/Sybil em canal passivo, privacidade de metadados
(EID/tamanho/tempo vazam), relógio confiável, nem a política de
aplicação (estados recebida→verificada→confiável→aplicada do
Aurix continuam necessários acima do BPA). BPSec padrão é
simétrico (HMAC/AES-GCM): distribuição/rotação de chaves e PKI
(COSE context ainda em draft) são custo real do projeto.

## Gap do ACL atual vs BPv7

| Aspecto | ACL atual | BPv7/BPSec |
|---|---|---|
| Fio | JSON próprio, quadro ≤64 KiB | CBOR, blocos primário/extensão/payload |
| Endereço | nome de nó string | EID `dtn:`/`ipn:` |
| Entrega | contato explícito em memória | BPA persistente, CLAs, CGR/plano de contato |
| Fragmentação | não | sim |
| Segurança fio | atestação fixture / envelope híbrido Aurix | BIB/BCB RFC 9172/9173 |
| Gestão | auditoria local | DTNMA/AMP (RFC 9675) |
| Interop | nenhuma | ION/HDTN/Hardy/dtn7-rs/… |
| Overhead medido | 424 B/quadro p/ payload ~31 B (13,5×) | CBOR bem menor; medir no spike |

## Requisitos para adotar

1. BPA externo em processo isolado (sidecar), Core intocado;
   Aurix fala com ele por IPC local autenticado e limitado.
2. Identidade: EID por nó/serviço Aurix; pin de fonte continua
   na camada Aurix (envelope híbrido) além do BPSec.
3. Chaves BPSec: geração, armazenamento, rotação, revogação
   com atraso (bundle já em trânsito), fail-closed sem pin.
4. Armazenamento: quotas por fonte/destino/prioridade, TTL,
   descarte explícito — nunca evicção silenciosa de aplicado.
   (Limites vivos do ACL atual ainda incompletos: ver E2/notas.)
5. CLAs por cenário: TCPCLv4 (online), arquivo/mule, broadcast
   passivo somente-recepção, gateway unidirecional; BTPU só
   quando sair de draft ou atrás de flag experimental.
6. Prioridade sem starvation: filas alta/baixa com aging e
   orçamento por janela de contato (E3 provou o mecanismo em
   fixture, não a política).
7. Observabilidade sem conteúdo: contagens/ids, DTNMA como
   referência; nada de payload/credencial em log/auditoria.
8. Atualização e supply chain: pin de versão+hash, scan,
   sandbox, fuzz de parser antes de qualquer uso (ver ION).

## Arquitetura proposta

```
[fonte] --BPv7/BPSec--> [BPA sidecar isolado] --IPC local--> [Aurix ACL boundary]
                              ^  CLAs: TCPCLv4 | arquivo | broadcast RX | gateway 1-via
                              |
                        [gateway externo]  (guarda, prioriza, nunca aplica)
Core Aurix offline: índice/cérebro respondem do já aplicado;
sincronização é controlada e posterior, nunca pré-requisito.
```

- Payload do bundle = envelope Aurix opaco (conteúdo público
  assinado); BPA não interpreta conteúdo, Aurix não interpreta fio.
- Gateway externo = BPA sem serviço de aplicação Aurix: custodia
  e prioriza, não aplica, não lê fila de sessão/cérebro (E3).
- Canal unidirecional = receptor sem caminho de retorno por
  construção (E2); repetição/FEC é do emissor (referência BTPU).
- Gestão (DTNMA): comandos/relatórios assíncronos assinados,
  autonomia local quando o gerente está inalcançável.

## Ameaças

- **Parser hostil**: histórico real de CVEs de parser CBOR/BPv7
  no ION (abaixo). Mitigação: isolamento, quotas antes de alocar,
  fuzz, versão pinada e corrigida.
- **Spam/exaustão de armazenamento** em canal passivo: qualquer
  um transmite; sem quota por fonte e custo de admissão, o nó
  enche. BPSec não resolve admissão.
- **Replay**: bundle válido repetido não pode reaplicar (E5 ok);
  replay adulterado com mesmo id é rejeitado, não só suprimido
  como duplicado (E2 reprovou, ciclo de correção revalidou).
- **Forjado/confusão de fonte**: sem pin, nada vira confiável
  (E5 ok); chave comprometida exige revogação com atraso aceito.
- **Custódia mentirosa/eclipse**: intermediário pode descartar,
  atrasar ou isolar; integridade é ponta-a-ponta, disponibilidade
  não é garantida — múltiplos transportes (E4) mitigam.
- **Metadados**: EID, tamanho, tempo e padrão de contato vazam
  mesmo com BCB; conteúdo público é o caso seguro inicial.
- **Relógio**: lifetime/idade dependem de tempo; nó sem relógio
  confiável precisa de bundle-age e limites conservadores.
- **Prioridade**: fluxo alta forjado pode starvar baixa; aging +
  quota por fonte.
- **Downgrade**: recusar BPv6/contexto fraco/sem verificador;
  fail-closed como hoje.

## ION-DTN: avaliação sem download

ION é a implementação de referência (NASA-JPL, C, MIT, BPv7 +
BPSec nativo/BSL, LTP, CFDP, AMS, uso em ISS/missões). **Mas a
verificação de vulnerabilidades reprova baixar/usar agora sem
pin cuidadoso**: a página oficial de segurança lista múltiplos
advisories High em 2026-09 a 2026-12 (parser de extension-block,
LTP, CFDP, IPND, DGR, AMS, BPSec BCB double-free, payload
zero-length DoS, BSL com IV/CEK fixos), sem SECURITY.md; CVEs
2026 com CVSS alto/crítico afetando até 4.2.0, correções em
alpha 4.2.1-a.x segundo registros de CVE, enquanto a página de
releases destaca 4.2.0. Fontes:
<https://github.com/nasa-jpl/ION-DTN/security> e
<https://github.com/nasa-jpl/ION-DTN/releases>.

Regra antes de qualquer download/uso: fonte oficial, versão
pinada com correções confirmadas advisory a advisory, hash/
assinatura conferidos, scan, build reproduzível quando possível,
módulos não usados desligados (CFDP/AMS/NM/DGR/IPND fora do
caminho inicial), execução em sandbox sem credencial, fuzz dos
parsers expostos e teste de interop. Alternativas a avaliar sob
a **mesma** regra (sem baixar neste dossiê): Hardy (Rust,
Apache-2.0), dtn7-rs, µD3TN, HDTN. Licença MIT/Apache-2.0 é
compatível com uso sem decidir a licença final do Aurix; AGPL
segue não aplicada por decisão do Lucas.

## Custos

Medidos em fixture (E1): quadro JSON atual 424 B médios,
overhead 13,5× sobre payload pequeno, snapshot ~642 B/bundle.
Repetição unidirecional 3× (E2) entregou 48/50 com 126 quadros
recebidos/78 duplicadas suprimidas: banda é o custo do sem-ack.

Estimativas de engenharia (ordem de grandeza, não compromisso):
spike sidecar+interop 2–4 semanas; adaptador Aurix+identidade/
chaves 4–8; CLA arquivo/broadcast/gateway 3–6; hardening/fuzz/
quotas 4–8; BTPU quando estabilizar 4–10. Infra: gateway é um
nó comum sempre-ligado; custo dominante é operação de chaves,
contatos e atualização segura, não licença (MIT/Apache-2.0) nem
API paga. Reimplementar BPA próprio custaria mais e entregaria
menos interop: rejeitado salvo evidência contrária em spike.

## Experimentos E1–E5 (limiar pré-fixado, fixtures)

Protocolo commitado antes de rodar (`6884cd1`); script
`research/acl_adoption_e1_e5.py`, resultado
`research/results-acl-adoption-e1-e5-2026-12-14.json`.
Core/gates intocados, externas 0.

- **E1 DTN local — PASSOU**: 50/50 aplicada a→b→c→d com restart
  no meio, custódia exata 50/50, intermediários sem doc 150/150,
  cérebro destino 50/50 offline braço 0, mesh duplicado moveu 0.
- **E2 unidirecional — REPROVOU (parcial)**: repetição 3× sem ack
  entregou/aplicou 48/50 (2 com perda total), 78 duplicadas
  suprimidas, retorno 0; mas 10 quadros adulterados com id já
  aplicado foram classificados como duplicada (0/10 rejeitados,
  0 aplicados — seguro no efeito, errado na classificação/
  auditoria). **Corrigido depois** (ciclo pré-registrado acima):
  validar estrutura/digest/proveniência antes do atalho de
  duplicado; E2 refeito 48 aplicadas, 78 duplicadas, 10/10
  adulterados rejeitados.
- **E3 gateway/Core offline — PASSOU**: gateway guardou 30 sem
  aplicar; janela 1 só alta (10) e cérebro Core respondeu 10/10
  offline, baixa ausente 20/20; janela 2 completou 30/30,
  inversão de prioridade 0, braço 0.
- **E4 múltiplos transportes — PASSOU**: 50 entregas via
  contato/broadcast/mule/gateway → 30 aplicadas exatas,
  20 duplicadas, 30 docs, cérebro 30/30 offline.
- **E5 segurança — PASSOU**: replay 50 reaplicou 0; conflito
  id/digest 10/10 rejeitado; forjado 20, expirado 10, adulterado
  20, campo-credencial 10, sem verificador 10 → 0 confiável/
  aplicada; snapshot forjado "aplicada" rebaixou 10/10.

Limite honesto: fixture prova máquina de estados/política
Aurix, **não** interoperabilidade BPv7/BPSec, rádio, satélite,
broadcast real nem aparelho. Nenhum BPA real foi executado.

## Próximos passos (ordem)

1. ~~Corrigir classificação de duplicado adulterado (E2)~~ feito;
   restam limites vivos de armazenamento, com gate próprio.
2. Spike sidecar: 2 candidatos (ex.: Hardy e ION pinado) sob a
   regra de vulnerabilidade acima; interop BPv7+BPSec entre eles
   e com o adaptador Aurix; medir overhead CBOR vs JSON atual.
3. Só então decidir BPA; BTPU atrás de flag até virar RFC.
4. Piloto gateway externo + broadcast RX com conteúdo público
   assinado, quotas e revogação exercitadas.
