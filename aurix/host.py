"""Host Aurix unificado: sessao + ACL/DTN + cerebro offline.

Um objeto, um indice local compartilhado, uma conectividade: bundles
ACL confiaveis enderecados a este no sao aplicados no indice que o
cerebro consulta offline; consultas a agentes rodam so sob concessao
da sessao; perguntas sem resposta e consultas offline enfileiram
sanitizadas/validadas e so saem em flush online explicito.

Snapshot/restore atomico dos tres componentes (sessao v3 + no ACL +
cerebro) sob checksum externo. Checksum sem chave NAO e autenticacao:
o restore revalida cada componente pelas regras dele (proveniencia
ACL reavaliada -- forjado alegando 'aplicada' rebaixa; pending do
cerebro tem de estar sanitizado; ledger/idempotencia da sessao sob o
checksum dela), exige consistencia cruzada (bundle 'aplicada' tem o
payload exato no indice compartilhado) e volta OFFLINE: bracos,
transportes e aparelho sao injetados pelo host, nunca persistidos.
Nada reaplica nem reexecuta no restore. Cache obsoleto: transicao
aplicada->nao-aplicada (revogacao/supersessao/despinagem, via
receive/frames/contato/promote/revalidate) purga do cache semantico
copia de corpo exato do payload que saiu; restore idem p/ revogada
e aplicada que nao sobreviveu a reavaliacao. Corpo diferente/manual
fica; forjado nao censura. Reaprendizado: braco que devolve corpo
retirado (revogada/substituida/despinada) exato ou variante por
contencao normalizada (embutido, caixa/espacos, fragmento >=20
chars; retirado curto so exato) nao volta ao cache/indice
'aprendido' nem a resposta (bloqueado_revogado, outbound
honesto; flush/braco local idem); texto contido em corpo
aplicada (versao nova citando a antiga) serve. Egresso: pergunta
que casa com retirado nao enfileira offline nem sai p/ braco
(bloqueado_revogado, outbound falso); retirada/flush/restore
purgam pending/outbound que casam, pending legitimo fica.
Consult idem: tarefa (texto/aninhada) que casa nao enfileira no
outbox, nao sai pelo transporte, nao gasta orcamento nem volta
em replay; retirada/flush/restore purgam outbox que casa.
Resposta de consult que casa e suprimida (bloqueado_revogado,
outbound honesto: transporte rodou) e o registro de
idempotencia dela e purgado -- replay bloqueia de novo,
nunca serve retirado cacheado ao chamador; retirada/flush/restore
purgam registro ok que casa, legitimo replayavel fica. Purga
imediata: entrada que retira (receive/frames/contato/promote/
revalidate), manutencao e snapshot purgam na hora copias
(cache/aprendido/pending/outbox/registro) de qualquer retirado
conhecido, inclusive tombstone-first; legitimo/manual ficam,
forjado nao censura. Titulo e copia: cache/aprendido com
titulo retirado purgam igual e sources.title retirado
suprime a resposta (manual fica no indice, nao serve titulo);
titulo longo (>=20) do proprio payload retirado e texto
retirado, curto/generico nao censura e mesmo titulo em
aplicada nova fica. Metadado e copia: source do cache e
id/links de aprendido retirados purgam, link retirado sai
de entrada manual, sources.source retirado suprime e
entrada de aplicada fica intacta. Variante Unicode
(zero-width/fullwidth/acento/homoglyph cirilico-grego)
e separador inserido (pontuacao/simbolo entre caracteres)
e leetspeak inequivoco (0/3/4/5/7/@/$) casam igual na
comparacao; repeticao de letras e espaco+caixa inseridos
de retirado longo idem (colapsada/compacta so na
contencao >=20, curto exato intacto); transposicao
local adjacente em token longo idem (1..len//10
trocas disjuntas, so na comparacao); palavra
inserida no meio de retirado longo idem (remover
1 token de candidato ate 64, contencao compacta);
ordem das palavras trocada idem (frase >=3 tokens
compacto >=20, multiconjunto contido/submulticonjunto);
vogais removidas idem (esqueleto consonantal sem
aeiou/espacos, contencao >=15); abreviacao conhecida
pt-BR idem (lista curta canonizada token a token,
contencao canonica >=20); silabas/blocos trocados em
token longo idem (anagrama exato >=20); numero por
extenso/digito, traducao EN curta, flexao genero/plural,
sinonimo curto, diminutivo/aumentativo, tempo verbal/
voz passiva, pronome trocado, adverbios multiplos,
pergunta invertida e artigo/possessivo/demonstrativo
trocados idem (listas curtas canonizadas
token a token,
contencao canonica >=20); ordem trocada combinada
com essas grafias idem
(multiconjunto canonico frase >=3 tokens compacto
canonico >=20); legitimo/aplicada
nessas grafias ficam.
Retirado codificado (base64/base64url/hex/percent/
entidade HTML/rot13/atbash, 1 nivel) casa igual; codificado
legitimo/aplicada ficam.
Viagem: contato e export_held (mule/
gateway) nao transportam revogado/substituido/barrado, sem
hops nem vencido; exportar consome 1 hop na copia.
Relogio monotonico: toda
entrada com ``now`` valida tipo/faixa e recusa rollback (now menor
que o maior ja observado) sem mutar nada -- sem piso, replay com
relogio para tras ressuscitaria bundle expirado/podado, doc de
cache vencido e concessao vencida. O piso persiste no snapshot e
restore com now abaixo dele recusa; snapshot antigo sem piso
adota o now do restore. Uso direto dos componentes e bypass do
operador, fora desta garantia. Fixtures/simulacao apenas:
sem radio, servico, aparelho, credencial ou dado privado.
"""

from __future__ import annotations

import base64
import binascii
import copy
import hashlib
import hmac
import html
import json
import re
import unicodedata
import urllib.parse
from collections import Counter
from collections.abc import Callable
from typing import Any

from aurix.acl import DTNNode, PassiveReceiver, SecurityBoundary
from aurix.agent_protocol import AgentMessage
from aurix.delegation import DelegationLedger
from aurix.mobile import MobileSession
from aurix.offline_brain import Arm, OfflineBrain, PrivacySanitizer
from aurix.session import AurixSession


def _checksum(state: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(
        {k: v for k, v in state.items() if k != "checksum"},
        sort_keys=True, ensure_ascii=False,
        separators=(",", ":")).encode()).hexdigest()


# Confusiveis cirilicos/gregos -> latino (homoglyph nao
# disfarca retirado). So na comparacao do _norm.
_CONFUSABLES = str.maketrans({
    "а": "a", "с": "c", "е": "e", "о": "o", "р": "p",
    "х": "x", "у": "y", "А": "a", "В": "b", "С": "c",
    "Е": "e", "Н": "h", "К": "k", "М": "m", "О": "o",
    "Р": "p", "Т": "t", "Х": "x",
    "α": "a", "ϲ": "c", "ε": "e", "η": "h", "κ": "k",
    "ν": "n", "ο": "o", "ρ": "p", "τ": "t", "χ": "x",
    "υ": "y", "Α": "a", "Β": "b", "Ε": "e", "Η": "h",
    "Ι": "i", "Κ": "k", "Μ": "m", "Ν": "n", "Ο": "o",
    "Ρ": "p", "Τ": "t", "Χ": "x", "Ζ": "z",
})


# Leetspeak inequivoco -> letra (1/2/6/8/9 ambiguos fora).
_LEET = str.maketrans({"0": "o", "3": "e", "4": "a",
                       "5": "s", "7": "t", "@": "a", "$": "s"})


# Abreviacao conhecida pt-BR -> forma cheia (lista curta,
# so na comparacao canonica de frase longa).
_ABBR = {"pq": "porque", "tb": "tambem", "hj": "hoje",
         "msg": "mensagem", "vc": "voce", "pra": "para",
         "mt": "muito", "qdo": "quando", "obg": "obrigado"}


# Numero em digito (forma pos-_norm: 0 leet vira "o",
# logo 20="2o", 10="1o", 100="1oo") -> extenso. Lista
# curta, so na comparacao canonica de frase longa;
# 3/4/5/7/0 isolados fora (colidem com letra no leet).
_NUM = {"1": "um", "2": "dois", "6": "seis", "8": "oito",
        "9": "nove", "1o": "dez", "11": "onze",
        "12": "doze", "16": "dezesseis", "18": "dezoito",
        "19": "dezenove", "2o": "vinte", "1oo": "cem"}


# Traducao EN curta -> PT (lista curta, so na comparacao
# canonica de frase longa).
_EN = {"document": "documento",
       "confidential": "confidencial", "secret": "segredo",
       "today": "hoje", "message": "mensagem",
       "because": "porque", "also": "tambem",
       "you": "voce", "thanks": "obrigado",
       "content": "conteudo", "public": "publico",
       "legitimate": "legitimo"}


# Flexao genero/plural -> base (lista curta, so na
# comparacao canonica de frase longa).
_FLEX = {"documentos": "documento",
         "confidenciais": "confidencial",
         "segredos": "segredo", "mensagens": "mensagem",
         "conteudos": "conteudo", "publica": "publico",
         "publicos": "publico", "publicas": "publico",
         "legitima": "legitimo", "legitimos": "legitimo",
         "legitimas": "legitimo"}


# Sinonimo curto -> base (lista curta, so na comparacao
# canonica de frase longa).
_SYN = {"arquivo": "documento", "reservado": "confidencial",
        "sigilo": "segredo", "recado": "mensagem",
        "pois": "porque", "material": "conteudo",
        "aberto": "publico", "valido": "legitimo"}


# Diminutivo/aumentativo -> base (lista curta, so na
# comparacao canonica de frase longa).
_DIM_AUG = {"documentinho": "documento",
            "documentao": "documento",
            "confidencialzinho": "confidencial",
            "segredinho": "segredo", "segredao": "segredo",
            "mensagenzinha": "mensagem",
            "mensagenzona": "mensagem",
            "conteudinho": "conteudo",
            "conteudao": "conteudo",
            "publicozinho": "publico",
            "legitimozinho": "legitimo"}


# Tempo verbal -> presente (lista curta, so na
# comparacao canonica de frase longa).
_VERB = {}
for _base, _forms in (
        ("envia", "enviou enviara enviando enviado "
                  "enviada enviados enviadas"),
        ("recebe", "recebeu recebera recebendo recebido "
                   "recebida recebidos recebidas"),
        ("guarda", "guardou guardara guardando guardado "
                   "guardada guardados guardadas"),
        ("apaga", "apagou apagara apagando apagado "
                  "apagada apagados apagadas"),
        ("mostra", "mostrou mostrara mostrando mostrado "
                   "mostrada mostrados mostradas")):
    _VERB.update({form: _base for form in _forms.split()})
del _base, _forms


# Auxiliar de voz passiva curta removido da canonizacao
# (nos dois lados, so na comparacao canonica longa).
_PASSIVE_AUX = {"foi", "foram", "era", "eram", "sera",
                "serao", "pela", "pelo", "pelas", "pelos"}


# Pronome sujeito -> ele (lista curta, so na comparacao
# canonica de frase longa; troca de pronome no meio nao
# disfarca retirado).
_PRON = {t: "ele" for t in
         "ela eles elas eu tu nos voce voces".split()}


# Adverbio curto removido da canonizacao (nos dois
# lados, so na comparacao canonica longa; adverbios
# multiplos inseridos trocando o original nao disfarcam).
_ADV_DROP = {"muito", "rapidamente", "sempre", "agora",
             "hoje", "ontem", "amanha", "ainda"}


# Interrogativo curto removido da canonizacao (nos
# dois lados, apos canonizar; pergunta invertida com
# verbo omitido nao disfarca retirado).
_QUESTION_DROP = {"qual", "quais", "quem", "onde",
                  "quando", "como"}


# Artigo curto removido da canonizacao (nos dois
# lados, apos canonizar; artigo trocado junto de
# possessivo/demonstrativo nao disfarca retirado).
_ARTICLE_DROP = {"o", "a", "os", "as", "um", "uma",
                 "uns", "umas"}


# Possessivo/demonstrativo -> este (lista curta, so
# na comparacao canonica de frase longa; troca de
# possessivo/demonstrativo nao disfarca retirado).
_POSS_DEM = {t: "este" for t in
             "meu minha meus minhas seu sua seus suas "
             "nosso nossa nossos nossas esta estes estas "
             "esse essa esses essas aquele aquela aqueles "
             "aquelas isto isso aquilo".split()}


def _norm(text: str) -> str:
    # Comparacao anti-evasao: NFKC (fullwidth/compat),
    # leetspeak dobrado antes de remover pontuacao/simbolo,
    # sem format chars (zero-width/bidi), marcas combinantes
    # (acento trocado nao disfarca retirado) nem pontuacao/
    # simbolo (separador inserido nao disfarca), homoglyph
    # cirilico/grego dobrado p/ latino. So comparacao:
    # texto servido/aplicada nunca e reescrito.
    folded = unicodedata.normalize("NFKC", text).translate(_LEET)
    stripped = "".join(
        ch for ch in unicodedata.normalize("NFKD", folded)
        if unicodedata.category(ch) not in ("Cf", "Mn", "Me")
        and unicodedata.category(ch)[0] not in ("P", "S"))
    return " ".join(
        stripped.translate(_CONFUSABLES).casefold().split())


_B64_TOKEN = re.compile(r"[A-Za-z0-9+/=_-]{20,}")
_HEX_TOKEN = re.compile(r"[0-9a-fA-F]{40,}")

# Cifra de substituicao simples -> texto (rot13 e
# atbash sao involucoes; so na comparacao decodificada).
_ROT13 = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "nopqrstuvwxyzabcdefghijklmNOPQRSTUVWXYZABCDEFGHIJKLM")
_ATBASH = str.maketrans(
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ",
    "zyxwvutsrqponmlkjihgfedcbaZYXWVUTSRQPONMLKJIHGFEDCBA")


def _decoded_variants(text: str) -> list[str]:
    """Textos decodificados (1 nivel): percent/entity/base64/hex/rot13/atbash.

    Codificar nao disfarca retirado: candidato que decodifica
    p/ texto retirado casa igual. Token invalido/binario e
    ignorado; codificado legitimo de outro conteudo nao censura.
    """
    out: list[str] = []
    for decoded in (urllib.parse.unquote(text),
                    html.unescape(text),
                    text.translate(_ROT13),
                    text.translate(_ATBASH)):
        if decoded != text:
            out.append(decoded)
    for token in _HEX_TOKEN.findall(text):
        if len(token) % 2 == 0:
            try:
                out.append(bytes.fromhex(token).decode())
            except (ValueError, UnicodeDecodeError):
                pass
    for token in _B64_TOKEN.findall(text):
        padded = token.rstrip("=")
        padded += "=" * (-len(padded) % 4)
        try:
            raw = base64.b64decode(padded, altchars=b"-_",
                                   validate=False)
            out.append(raw.decode())
        except (binascii.Error, ValueError, UnicodeDecodeError):
            pass
    return out


def _collapsed(norm: str) -> str:
    # Repeticao de letras nao disfarca retirado longo:
    # "veelhoo" colapsa p/ "velho" so nesta comparacao.
    return re.sub(r"(.)\1+", r"\1", norm)


def _is_transposed(a: str, b: str) -> bool:
    # Transposicao local nao disfarca retirado longo: mesmo
    # comprimento >=20, diferindo so por trocas adjacentes
    # disjuntas (1..len//10, caracteres distintos).
    if len(a) != len(b) or len(a) < 20:
        return False
    swaps = 0
    i = 0
    while i < len(a):
        if a[i] == b[i]:
            i += 1
            continue
        if i + 1 >= len(a) or a[i] == a[i + 1] \
                or a[i] != b[i + 1] or a[i + 1] != b[i]:
            return False
        swaps += 1
        i += 2
    return 1 <= swaps <= max(1, len(a) // 10)


def _long_tokens(bodies: set[str]) -> set[str]:
    # Tokens longos e compacto (sem espacos) de cada corpo.
    out: set[str] = set()
    for body in bodies:
        if not body:
            continue
        norm = _norm(body)
        out.update(t for t in norm.split() if len(t) >= 20)
        compact = norm.replace(" ", "")
        if len(compact) >= 20:
            out.add(compact)
    return out


def _matches_retired(text: Any, retired: set[str],
                     applied: set[str],
                     _decoded: bool = False) -> bool:
    """Contencao normalizada dois sentidos; aplicada e excecao."""
    if not isinstance(text, str):
        return False
    norm = _norm(text)
    if not norm:
        return False
    if any(norm in _norm(body) for body in applied if body):
        return False
    for body in retired:
        gone = _norm(body)
        if not gone:
            continue
        if len(gone) < 20:
            if norm == gone:
                return True
        elif gone in norm or (len(norm) >= 20 and norm in gone):
            return True
    # Auxiliares so p/ contencao longa: curto com letra dupla
    # legitima ("carro") nao casa retirado curto ("caro") e
    # espaco+caixa inseridos ("VELH OTOK...") nao disfarcam.
    for fold in (_collapsed, lambda n: n.replace(" ", "")):
        folded = fold(norm)
        if len(folded) >= 20 and any(
                folded in fold(_norm(body))
                for body in applied if body):
            continue
        for body in retired:
            gone = fold(_norm(body))
            if len(gone) >= 20 and (gone in folded or
                                    (len(folded) >= 20
                                     and folded in gone)):
                return True
    # Transposicao local em token longo: excecao de aplicada
    # na mesma comparacao (aplicada transposta serve).
    cand = [t for t in norm.split() if len(t) >= 20]
    if cand and not any(
            _is_transposed(c, t)
            for c in cand for t in _long_tokens(applied)):
        if any(_is_transposed(c, t)
               for c in cand for t in _long_tokens(retired)):
            return True
    # Palavra inserida nao disfarca retirado longo: remover
    # exatamente 1 token (candidato ate 64) e comparar o
    # restante compacto; excecao de aplicada idem.
    tokens = norm.split()
    if 2 <= len(tokens) <= 64:
        variants = ["".join(tokens[:i] + tokens[i + 1:])
                    for i in range(len(tokens))]

        def _hit(bodies: set[str]) -> bool:
            compacts = [c for c in (
                _norm(b).replace(" ", "") for b in bodies if b)
                if len(c) >= 20]
            return any(
                gone in variant
                or (len(variant) >= 20 and variant in gone)
                for variant in variants for gone in compacts)

        if not _hit(applied) and _hit(retired):
            return True
    # Ordem das palavras nao disfarca frase retirada longa:
    # multiconjunto de tokens dela contido no candidato
    # (ate 64), ou candidato >=3 tokens/compacto >=20
    # submulticonjunto dela; excecao de aplicada idem.
    if 3 <= len(tokens) <= 64:
        cand_count = Counter(tokens)

        def _phrase_hit(bodies: set[str]) -> bool:
            for body in bodies:
                if not body:
                    continue
                btoks = _norm(body).split()
                if len(btoks) < 3:
                    continue
                bcount = Counter(btoks)
                if sum(len(t) for t in btoks) >= 20 \
                        and bcount <= cand_count:
                    return True
                if sum(len(t) for t in tokens) >= 20 \
                        and cand_count <= bcount:
                    return True
            return False

        if not _phrase_hit(applied) and _phrase_hit(retired):
            return True
    # Vogais removidas nao disfarcam retirado longo:
    # esqueleto consonantal (sem aeiou/espacos, sobre
    # _norm) contido nos dois sentidos >=15; excecao de
    # aplicada no mesmo esqueleto.
    def _skeleton(body_norm: str) -> str:
        return re.sub(r"[aeiou]", "", body_norm.replace(" ", ""))

    cand_skel = _skeleton(norm)
    if len(cand_skel) >= 15:
        def _skel_hit(bodies: set[str]) -> bool:
            return any(
                len(gone) >= 15
                and (gone in cand_skel or cand_skel in gone)
                for gone in (_skeleton(_norm(b))
                             for b in bodies if b))

        if not _skel_hit(applied) and _skel_hit(retired):
            return True
    # Abreviacao conhecida, numero extenso/digito,
    # traducao EN curta, flexao genero/plural, sinonimo
    # curto, diminutivo/aumentativo, tempo verbal, voz
    # passiva curta, pronome trocado, adverbios multiplos,
    # pergunta invertida e artigo/possessivo/demonstrativo
    # trocados nao disfarcam retirado longo:
    # canoniza token a token (listas curtas, auxiliar
    # passivo/adverbio/interrogativo/artigo fora)
    # nos dois lados e compara contencao
    # canonica >=20; ordem trocada combinada idem via
    # multiconjunto canonico (frase >=3 tokens, compacto
    # canonico >=20, candidato ate 64); excecao de
    # aplicada idem nos dois.
    def _canon_token(t: str) -> str:
        for table in (_ABBR, _NUM, _EN, _FLEX, _SYN,
                      _DIM_AUG, _VERB, _PRON, _POSS_DEM):
            t = table.get(t, t)
        return t

    def _canon(body_norm: str) -> str:
        # Remove apos canonizar: hj/today -> hoje e
        # mt -> muito tambem saem dos dois lados.
        return " ".join(ct for ct in
                        (_canon_token(t)
                         for t in body_norm.split())
                        if ct not in _PASSIVE_AUX
                        and ct not in _ADV_DROP
                        and ct not in _QUESTION_DROP
                        and ct not in _ARTICLE_DROP)

    cand_canon = _canon(norm)
    if len(cand_canon) >= 20:
        def _canon_hit(bodies: set[str]) -> bool:
            return any(
                len(gone) >= 20
                and (gone in cand_canon
                     or cand_canon in gone)
                for gone in (_canon(_norm(b))
                             for b in bodies if b))

        if not _canon_hit(applied) and _canon_hit(retired):
            return True
        cand_ctoks = cand_canon.split()
        has_question = any(
            _canon_token(t) in _QUESTION_DROP for t in tokens)
        if 3 <= len(cand_ctoks) <= 64:
            cand_ccount = Counter(cand_ctoks)

            def _canon_phrase_hit(bodies: set[str]) -> bool:
                for body in bodies:
                    if not body:
                        continue
                    btoks = _canon(_norm(body)).split()
                    if len(btoks) < 3:
                        continue
                    bcount = Counter(btoks)
                    if sum(len(t) for t in btoks) >= 20 \
                            and bcount <= cand_ccount:
                        return True
                    if sum(len(t) for t in cand_ctoks) >= 20 \
                            and cand_ccount <= bcount:
                        return True
                    # Pergunta embutida (prefixo de copia):
                    # interrogativo presente e quase todo o
                    # candidato canonico esta no corpo.
                    if has_question:
                        inter = cand_ccount & bcount
                        n = sum(inter.values())
                        if n >= 5 \
                                and n >= len(cand_ctoks) - 2 \
                                and sum(len(t) * c for t, c
                                        in inter.items()) >= 20:
                            return True
                return False

            if not _canon_phrase_hit(applied) \
                    and _canon_phrase_hit(retired):
                return True
    # Prefixo/sufixo removido nao disfarca retirado
    # longo: pareamento distinto token a token sobre
    # _norm (exato, ou retirado sem 1 letra do inicio/fim,
    # ou sem 2 se token >=6 e candidato >=3), corpo
    # (3..128 tokens) todo coberto ou candidato (3..64)
    # todo coberto, >=3 pareados, >=2 truncados e
    # truncados >= metade (ou combinado com ordem:
    # >=3 exatos, pareados >= candidato-2 e >= corpo-2,
    # copia embutida idem), compacto pareado >=20;
    # excecao de aplicada no mesmo pareamento.
    if 3 <= len(tokens) <= 64:
        def _trunc_forms(b: str) -> set[str]:
            if len(b) < 4:
                return set()
            forms = {b[1:], b[:-1]}
            if len(b) >= 6:
                forms |= {b[2:], b[:-2]}
            return {f for f in forms if len(f) >= 3}

        def _trunc_hit(bodies: set[str]) -> bool:
            for body in bodies:
                if not body:
                    continue
                btoks = _norm(body).split()
                if not 3 <= len(btoks) <= 128:
                    continue
                forms = [_trunc_forms(b) for b in btoks]
                all_forms = set().union(*forms)
                if sum(t in all_forms for t in tokens) < 2:
                    continue
                adj = [[j for j, b in enumerate(btoks)
                        if t == b or t in forms[j]]
                       for t in tokens]
                match_b = [-1] * len(btoks)

                def _augment(i: int, seen: list[bool]) -> bool:
                    for j in adj[i]:
                        if seen[j]:
                            continue
                        seen[j] = True
                        if match_b[j] < 0 or _augment(
                                match_b[j], seen):
                            match_b[j] = i
                            return True
                    return False

                matched = sum(
                    _augment(i, [False] * len(btoks))
                    for i in range(len(tokens)))
                if matched < 3 or (matched != len(tokens)
                                   and matched != len(btoks)):
                    continue
                pairs = [(tokens[i], btoks[j])
                         for j, i in enumerate(match_b)
                         if i >= 0]
                trunc = sum(c != b for c, b in pairs)
                # Combinado truncado+ordem: candidato todo
                # pareado com >=3 exatos ancora a frase
                # mesmo com truncados < metade.
                if trunc >= 2 \
                        and sum(len(b) for _c, b in pairs) >= 20 \
                        and (trunc * 2 >= matched
                             or (matched - trunc >= 3
                                 and matched >= len(tokens) - 2
                                 and matched >= len(btoks) - 2)):
                    return True
            return False

        if not _trunc_hit(applied) and _trunc_hit(retired):
            return True
    # Silabas/blocos trocados nao disfarcam retirado
    # longo: token/compacto candidato >=20 anagrama exato
    # de token longo/compacto retirado; excecao de
    # aplicada no mesmo anagrama.
    anagram_cand = list(cand)
    compact = norm.replace(" ", "")
    if len(tokens) > 1 and len(compact) >= 20:
        anagram_cand.append(compact)
    if anagram_cand:
        def _anagram_hit(bodies: set[str]) -> bool:
            return any(
                len(c) == len(t) and sorted(c) == sorted(t)
                for c in anagram_cand
                for t in _long_tokens(bodies))

        if not _anagram_hit(applied) \
                and _anagram_hit(retired):
            return True
    if not _decoded:
        return any(_matches_retired(decoded, retired, applied,
                                    _decoded=True)
                   for decoded in _decoded_variants(text))
    return False


def _long_title(payload: dict[str, Any]) -> str | None:
    """Titulo de payload >=20 chars e texto retirado tambem;
    curto/generico ("Doc") nao censura copia legitima."""
    title = payload.get("title")
    return title if isinstance(title, str) \
        and len(_norm(title)) >= 20 else None


def _retired_bodies_of(store: dict[str, Any],
                       applied: set[str]) -> set[str]:
    retired = {r["bundle"]["payload"]["body"]
               for r in store.values()
               if (r["state"] == "revogada" and not
                   r["bundle"]["payload"].get("revoked"))
               or (r["state"] == "confiavel"
                   and r["reason"] == "substituida")
               or (r["state"] == "verificada"
                   and r["reason"] == "proveniencia_revogada")}
    retired |= {t for r in store.values()
                if r["bundle"]["payload"]["body"] in retired
                and (t := _long_title(r["bundle"]["payload"]))}
    # Replay barrado pela guarda (tombstone-first/downgrade) fica
    # confiavel/sink_recusou, mas o corpo ja esta retirado por
    # tombstone revogada ou aplicada mais nova da mesma chave/
    # fonte: copias dele tambem sao retirado. Forjado sozinho
    # nao cria retirada (exige aplicada/tombstone confiavel).
    guards = [r for r in store.values()
              if r["state"] == "aplicada"
              or (r["state"] == "revogada"
                  and r["bundle"]["payload"].get("revoked"))]
    for record in store.values():
        payload = record["bundle"]["payload"]
        if record["state"] == "aplicada" or payload.get("revoked"):
            continue
        for guard in guards:
            gp = guard["bundle"]["payload"]
            if gp["source"] == payload["source"] \
                    and gp["id"] == payload["id"] \
                    and guard["bundle"]["source"] \
                    == payload["source"] \
                    and (guard["bundle"]["created_at"]
                         > record["bundle"]["created_at"]
                         or (gp.get("revoked")
                             and guard["bundle"]["created_at"]
                             == record["bundle"]["created_at"])):
                retired.add(payload["body"])
                if title := _long_title(payload):
                    retired.add(title)
                break
    return retired - applied


def _purge_cache_matching(cache: Any, retired: set[str],
                          applied: set[str]) -> int:
    # Titulo tambem e copia: titulo=corpo retirado com corpo
    # legitimo vazava em sources.title/snapshot.
    stale = [doc_id for doc_id, d in cache._docs.items()
             if _matches_retired(d["body"], retired, applied)
             or _matches_retired(d["title"], retired, applied)
             or _matches_retired(d["source"], retired, applied)]
    for doc_id in stale:
        del cache._docs[doc_id]
    return len(stale)


def _purge_learned_matching(index: Any, retired: set[str],
                            applied: set[str],
                            protected: Any = ()) -> int:
    # Metadado tambem e copia: cache source / aprendido id e
    # links retirados purgam; link retirado sai de entrada
    # manual (entrada fica), aplicada protegida intacta.
    removed = 0
    for (source, cid), entry in list(index._entries.items()):
        if source != "aprendido" and (source, cid) not in protected:
            entry["links"] = [
                link for link in entry["links"]
                if not _matches_retired(link, retired, applied)]
        if source == "aprendido" and (
                _matches_retired(entry["body"], retired, applied)
                or _matches_retired(entry["title"], retired,
                                    applied)
                or _matches_retired(cid, retired, applied)
                or any(_matches_retired(link, retired, applied)
                       for link in entry["links"])):
            try:
                index.remove(source, cid)
                removed += 1
            except (ValueError, AttributeError):
                pass
    return removed


def _purge_queue_matching(brain: Any, retired: set[str],
                          applied: set[str]) -> int:
    """Pending/outbound com retirado nao persistem nem saem."""
    before = len(brain.pending)
    brain.pending = [q for q in brain.pending
                     if not _matches_retired(q, retired, applied)]
    brain.outbound = [q for q in brain.outbound
                      if not _matches_retired(q, retired, applied)]
    return before - len(brain.pending)


def _task_matches_retired(task: Any, retired: set[str],
                          applied: set[str]) -> bool:
    """Strings da tarefa (chaves/valores/aninhadas e juncao)."""
    texts: list[str] = []

    def walk(value: Any) -> None:
        if isinstance(value, str):
            texts.append(value)
        elif isinstance(value, dict):
            for key, item in value.items():
                walk(key)
                walk(item)
        elif isinstance(value, (list, tuple, set)):
            for item in value:
                walk(item)

    walk(task)
    return any(_matches_retired(t, retired, applied)
               for t in texts) or _matches_retired(
                   " ".join(texts), retired, applied)


def _purge_outbox_matching(session: Any, retired: set[str],
                           applied: set[str]) -> int:
    """Outbox com retirado nao persiste nem sai; queued id sai
    do registro p/ nao virar replay fantasma."""
    queue = session.outbox._queue
    kept = [(m, g) for m, g in queue
            if not _task_matches_retired(m.payload, retired, applied)]
    kept_ids = {m.message_id for m, _ in kept}
    removed = [m.message_id for m, _ in queue
               if m.message_id not in kept_ids]
    session.outbox._queue = kept
    for mid in removed:
        seen = session._seen.get(mid)
        if seen is not None and seen.get("status") == "queued":
            session._seen.pop(mid, None)
    return len(queue) - len(kept)


def _purge_seen_matching(session: Any, retired: set[str],
                         applied: set[str]) -> int:
    """Registro ok com payload retirado nao serve em replay."""
    doomed = [mid for mid, seen in session._seen.items()
              if seen.get("payload") is not None
              and _task_matches_retired(seen["payload"], retired,
                                        applied)]
    for mid in doomed:
        session._seen.pop(mid, None)
    return len(doomed)


class AurixHost:
    """Sessao + ACL + cerebro sobre o mesmo indice local."""

    def __init__(self, *, session: AurixSession, acl: DTNNode,
                 brain: OfflineBrain,
                 audit_capacity: int | None = None) -> None:
        if audit_capacity is not None and (
                type(audit_capacity) is not int
                or audit_capacity != session.audit_capacity):
            raise ValueError(
                "host audit is the session audit; capacities must match")
        if acl.index is not session.index or acl._sink is not None:
            raise ValueError("acl node must apply into the session index")
        if brain.index is not session.index:
            raise ValueError("brain must search the session index")
        self.session, self.acl, self.brain = session, acl, brain
        self.name = acl.name
        self._last_now: int | None = None

    @property
    def last_now(self) -> int | None:
        return self._last_now

    def _check_now(self, now: int) -> None:
        if type(now) is not int or not 0 <= now <= 2**40:
            raise ValueError("now must be an int in 0..2**40")
        if self._last_now is not None and now < self._last_now:
            raise ValueError("clock rollback refused")

    def _advance_now(self, now: int) -> None:
        # now observado vira piso mesmo se a operacao depois
        # recusar por outro motivo: o tempo nao volta atras.
        self._check_now(now)
        self._last_now = now

    def _applied_bodies(self) -> dict[str, str]:
        return {bid: r["bundle"]["payload"]["body"]
                for bid, r in self.acl._store.items()
                if r["state"] == "aplicada"}

    def _applied_keys(self) -> set[tuple[str, str]]:
        return {(r["bundle"]["payload"]["source"],
                 r["bundle"]["payload"]["id"])
                for r in self.acl._store.values()
                if r["state"] == "aplicada"}

    def _applied_texts(self) -> set[str]:
        """Corpos + titulos longos de aplicada: excecao da
        purga (versao nova com mesmo titulo longo fica)."""
        texts = set(self._applied_bodies().values())
        texts |= {t for r in self.acl._store.values()
                  if r["state"] == "aplicada"
                  and (t := _long_title(r["bundle"]["payload"]))}
        return texts

    def _purge_stale_cache(self, before: dict[str, str]) -> int:
        # Purga imediata: transicao aplicada->nao-aplicada E
        # qualquer retirado conhecido (tombstone-first: corpo
        # nunca aplicado aqui) tiram copias de cache/aprendido/
        # pending/outbox/registro ja na retirada, sem esperar
        # pergunta/flush/restore. Retorna so cache purgado
        # (contrato de contagem existente).
        still = self._applied_texts()
        gone = ({body for bid, body in before.items()
                 if self.acl.state_of(bid) != "aplicada"}
                | self._retired_bodies()) - still
        if not gone:
            return 0
        _purge_learned_matching(self.session.index, gone, still,
                                self._applied_keys())
        _purge_queue_matching(self.brain, gone, still)
        _purge_outbox_matching(self.session, gone, still)
        _purge_seen_matching(self.session, gone, still)
        return _purge_cache_matching(self.brain.cache, gone, still)

    def _purge_retired_copies(self) -> int:
        return self._purge_stale_cache(self._applied_bodies())

    def _purge_copies_of(self, retired: set[str]) -> int:
        """Contato local: retirado conhecido do par purga copias
        daqui mesmo sem o corpo viajar (tombstone nao carrega
        corpo; a instrucao de purga e local ao contato)."""
        still = self._applied_texts()
        gone = retired - still
        if not gone:
            return 0
        _purge_learned_matching(self.session.index, gone, still,
                                self._applied_keys())
        _purge_queue_matching(self.brain, gone, still)
        _purge_outbox_matching(self.session, gone, still)
        _purge_seen_matching(self.session, gone, still)
        return _purge_cache_matching(self.brain.cache, gone, still)

    def _retired_bodies(self) -> set[str]:
        return _retired_bodies_of(
            self.acl._store, self._applied_texts())

    def _suppress_retired(self, result: dict[str, Any]
                          ) -> dict[str, Any]:
        retired = self._retired_bodies()
        if not retired:
            return result
        applied = self._applied_texts()
        _purge_cache_matching(self.brain.cache, retired, applied)
        _purge_learned_matching(self.session.index, retired,
                                applied, self._applied_keys())
        _purge_queue_matching(self.brain, retired, applied)
        _purge_outbox_matching(self.session, retired, applied)
        answer = result.get("answer")
        # sources.title tambem serve texto: entrada manual com
        # titulo retirado fica no indice, mas nao serve o titulo.
        titles = [s.get(field)
                  for s in result.get("sources") or []
                  if isinstance(s, dict)
                  for field in ("title", "source")]
        if result.get("status") == "ok" and (
                _matches_retired(answer, retired, applied)
                or any(_matches_retired(t, retired, applied)
                       for t in titles)):
            return {"status": "bloqueado_revogado", "origin": "local",
                    "answer": None, "sources": [],
                    "outbound": bool(result.get("outbound"))}
        return result

    # Auditoria unica host=sessao (anel limitado, descartes
    # contados); ids/contagens apenas, nunca payload/texto.
    @property
    def audit(self) -> list[dict[str, Any]]:
        return self.session.audit

    @property
    def audit_dropped(self) -> int:
        return self.session.audit_dropped

    @property
    def audit_capacity(self) -> int:
        return self.session.audit_capacity

    @property
    def online(self) -> bool:
        return self.brain.online

    def set_online(self, online: bool) -> None:
        """Conectividade unica; religar nao envia nada sozinho."""
        self.brain.online = bool(online)
        self.session.log_audit({"kind": "conectividade",
                           "online": self.brain.online})

    # -- entrada ACL (passiva/DTN) -> indice -> cerebro offline -------
    def receive_bundle(self, bundle: Any, *, now: int,
                       via: str = "contato") -> dict[str, Any]:
        self._advance_now(now)
        before = self._applied_bodies()
        result = self.acl.receive(bundle, now=now, via=via)
        purged = self._purge_stale_cache(before)
        if purged:
            result = {**result, "cache_purged": purged}
        entry = {"kind": "acl", "bundle_id": result["bundle_id"],
                 "state": result["state"]}
        if result.get("evicted"):
            entry["evicted"] = result["evicted"]
        if result.get("cache_purged"):
            entry["cache_purged"] = result["cache_purged"]
        self.session.log_audit(entry)
        return result

    def receive_frames(self, frames: list[str], *,
                       now: int) -> dict[str, int]:
        """Broadcast passivo: so entra, nenhum retorno ao emissor."""
        self._advance_now(now)
        before = self._applied_bodies()
        counts = PassiveReceiver(self.acl).receive_frames(frames,
                                                          now=now)
        purged = self._purge_stale_cache(before)
        if purged:
            counts = {**counts, "cache_purged": purged}
        self.session.log_audit({"kind": "broadcast", **counts})
        return counts

    def export_held(self, *, now: int) -> list[dict[str, Any]]:
        """Bundles p/ mule/gateway sob o relogio do host.

        Mesmo filtro do contato: revogado/substituido/barrado,
        sem hops e vencido em ``now`` nao viajam; copia exportada
        consome 1 hop. Auditoria so contagem, nunca payload.
        """
        self._advance_now(now)
        bundles = self.acl.held_bundles(now=now)
        self.session.log_audit({"kind": "exportacao",
                                "bundles": len(bundles)})
        return bundles

    def contact(self, other: AurixHost, *, now: int) -> dict[str, int]:
        """Contato DTN explicito: so bundles ACL viajam.

        Fila da sessao, pending do cerebro e auditoria sao locais
        e nunca entram no contato. Consigo mesmo ou nome repetido
        (custodia ambigua) e recusado sem mover nada.
        """
        if not isinstance(other, AurixHost) or other is self \
                or other.name == self.name:
            raise ValueError("contact needs a distinct named host")
        # Piso dos dois lados antes de mover qualquer bundle.
        self._check_now(now)
        other._check_now(now)
        self._advance_now(now)
        other._advance_now(now)
        before, other_before = (self._applied_bodies(),
                                other._applied_bodies())
        moved = self.acl.contact(other.acl, now=now)
        purged = self._purge_stale_cache(before) \
            + other._purge_stale_cache(other_before) \
            + self._purge_copies_of(other._retired_bodies()) \
            + other._purge_copies_of(self._retired_bodies())
        if purged:
            moved = {**moved, "cache_purged": purged}
        self.session.log_audit({"kind": "contato", "peer": other.name,
                           **moved})
        return moved

    @classmethod
    def mesh_round(cls, hosts: list[AurixHost], *,
                   now: int) -> dict[str, int]:
        """Anel explicito de hosts, sem descoberta nem centro.

        Valida todos antes do primeiro contato: lista invalida nao
        move bundle nenhum. Retorna contatos e bundles movidos.
        """
        if not isinstance(hosts, list) or len(hosts) < 2 \
                or not all(isinstance(h, cls) for h in hosts) \
                or len({id(h) for h in hosts}) != len(hosts) \
                or len({h.name for h in hosts}) != len(hosts):
            raise ValueError("mesh needs >=2 distinct named hosts")
        for host in hosts:  # piso de todos antes do 1o contato
            host._check_now(now)
        for host in hosts:
            host._advance_now(now)
        sent = received = 0
        for i, host in enumerate(hosts):
            moved = host.contact(hosts[(i + 1) % len(hosts)], now=now)
            sent += moved["sent"]
            received += moved["received"]
        return {"contacts": len(hosts), "sent": sent,
                "received": received}

    def promote_pending(self, *, now: int) -> int:
        """Pin/verificador chegou depois: reavalia 'verificada'.

        Explicito (restart nunca promove sozinho); forjado continua
        fora e so destino compativel aplica no indice do cerebro.
        """
        self._advance_now(now)
        before = self._applied_bodies()
        promoted = self.acl.promote_pending(now=now)
        purged = self._purge_stale_cache(before)
        entry = {"kind": "promocao", "promoted": promoted}
        if purged:
            entry["cache_purged"] = purged
        self.session.log_audit(entry)
        return promoted

    def revalidate_trust(self, *, now: int) -> dict[str, int]:
        """Pin removido/rotacao: rebaixa despinado e tira do indice
        do cerebro; auditoria so contagens."""
        self._advance_now(now)
        before = self._applied_bodies()
        result = self.acl.revalidate_trust(now=now)
        purged = self._purge_stale_cache(before)
        if purged:
            result = {**result, "cache_purged": purged}
        self.session.log_audit({"kind": "revalidacao", **result})
        return result

    def maintenance(self, *, now: int) -> dict[str, int]:
        """Expiracao/poda explicita ACL+cache, sem enviar nada.

        now invalido/rollback recusa antes de mutar qualquer
        componente; aplicada e pending nunca saem; auditoria so
        contagens.
        """
        self._advance_now(now)
        acl = self.acl.expire_sweep(now=now)
        result = {"acl_expired": acl["expired"],
                  "acl_purged": acl["purged"],
                  "acl_kept_aplicada": acl["kept_aplicada"],
                  "cache_purged": self.brain.expire_sweep(now=now)
                  + self._purge_retired_copies()}
        self.session.log_audit({"kind": "manutencao", **result})
        return result

    # -- cerebro offline / bracos sob demanda --------------------------
    def ask(self, query: str, *, now: int) -> dict[str, Any]:
        self._advance_now(now)
        retired = self._retired_bodies()
        applied = self._applied_texts()
        if retired and _matches_retired(query, retired, applied):
            # Nao enfileira offline nem sai p/ braco online.
            _purge_cache_matching(self.brain.cache, retired, applied)
            _purge_learned_matching(self.session.index, retired,
                                    applied, self._applied_keys())
            _purge_queue_matching(self.brain, retired, applied)
            _purge_outbox_matching(self.session, retired, applied)
            result = {"status": "bloqueado_revogado",
                      "origin": "local", "answer": None,
                      "sources": [], "outbound": False}
        else:
            result = self._suppress_retired(
                self.brain.ask(query, now=now))
        self.session.log_audit({"kind": "pergunta",
                           "status": result["status"],
                           "origin": result["origin"],
                           "outbound": result["outbound"]})
        return result

    # -- sessao sob concessao ------------------------------------------
    def consult(self, agent_id: str, task: Any, *, grant_id: str,
                now: int, scope: str = "consult",
                message_id: str | None = None) -> dict[str, Any]:
        self._advance_now(now)
        retired = self._retired_bodies()
        applied = self._applied_texts()
        if retired and _task_matches_retired(task, retired, applied):
            # Nao enfileira offline, nao sai online, nao gasta
            # orcamento e replay pre-retirada nao volta.
            _purge_cache_matching(self.brain.cache, retired, applied)
            _purge_learned_matching(self.session.index, retired,
                                    applied, self._applied_keys())
            _purge_queue_matching(self.brain, retired, applied)
            _purge_outbox_matching(self.session, retired, applied)
            entry: dict[str, Any] = {
                "kind": "consult", "status": "bloqueado_revogado"}
            if isinstance(agent_id, str) and len(agent_id) <= 64 \
                    and all(c.isalnum() or c in "_-"
                            for c in agent_id):
                entry["agent"] = agent_id
            self.session.log_audit(entry)
            return {"status": "bloqueado_revogado",
                    "message_id": message_id,
                    "agent_id": agent_id, "duplicate": False,
                    "outbound": False}
        result = self.session.consult(
            agent_id, task, grant_id=grant_id, now=now,
            online=self.online, scope=scope, message_id=message_id)
        if retired and result.get("status") == "ok" \
                and _task_matches_retired(result.get("payload"),
                                          retired, applied):
            _purge_seen_matching(self.session, retired, applied)
            self.session.log_audit(
                {"kind": "consult", "status": "bloqueado_revogado"})
            return {"status": "bloqueado_revogado",
                    "message_id": result.get("message_id"),
                    "agent_id": agent_id, "duplicate": False,
                    "outbound": True, "payload": None}
        return result

    def flush(self, *, now: int) -> dict[str, Any]:
        """Sincronizacao controlada: offline nao envia nada."""
        self._advance_now(now)
        retired = self._retired_bodies()
        applied = self._applied_texts()
        purged = _purge_queue_matching(
            self.brain, retired, applied) if retired else 0
        if retired:
            _purge_outbox_matching(self.session, retired, applied)
        if not self.online:
            result = {"online": False,
                      "session": self.session.flush(now=now,
                                                    online=False),
                      "brain_pending": len(self.brain.pending)}
        else:
            result = {"online": True,
                      "session": self.session.flush(now=now),
                      "brain": ["bloqueado_revogado"] * purged
                      + [self._suppress_retired(r)["status"]
                         for r in
                         self.brain.flush_pending(now=now)]}
        if retired:
            _purge_seen_matching(self.session, retired, applied)
        self.session.log_audit({"kind": "flush", "online": self.online})
        return result

    # -- restart atomico dos tres componentes --------------------------
    def snapshot_state(self) -> dict[str, Any]:
        # Snapshot nunca exporta copia de retirado fora do
        # registro ACL (guarda anti-replay): purga antes.
        self._purge_retired_copies()
        state = {"version": 1, "kind": "aurix-host", "name": self.name,
                 "last_now": self._last_now,
                 "session": self.session.snapshot_state(),
                 "acl": self.acl.snapshot_state(),
                 "brain": self.brain.snapshot_state()}
        state["checksum"] = _checksum(state)
        return state

    @classmethod
    def restore_state(cls, state: Any, *, boundary: SecurityBoundary,
                      now: int,
                      transports: dict[str, Callable[
                          [AgentMessage], AgentMessage]],
                      ledger: DelegationLedger | None = None,
                      mobile: MobileSession | None = None,
                      arms: list[Arm] | None = None,
                      sanitizer: PrivacySanitizer | None = None,
                      model: Callable[[str], str] | None = None,
                      audit_capacity: int = 10000) -> AurixHost:
        """Host novo ou ValueError; nada meio-restaurado, volta
        offline, sink/transporte/braco nenhum e acionado."""
        if not isinstance(state, dict) or set(state) not in (
                {"version", "kind", "name", "session", "acl", "brain",
                 "checksum"},
                {"version", "kind", "name", "last_now", "session",
                 "acl", "brain", "checksum"}) \
                or state["version"] != 1 \
                or state["kind"] != "aurix-host" \
                or not isinstance(state["checksum"], str) \
                or not hmac.compare_digest(state["checksum"],
                                           _checksum(state)):
            raise ValueError("invalid or tampered host snapshot")
        last_now = state.get("last_now")
        if last_now is not None and (type(last_now) is not int
                                     or not 0 <= last_now <= 2**40):
            raise ValueError("invalid host clock floor")
        if type(now) is not int or not 0 <= now <= 2**40:
            raise ValueError("now must be an int in 0..2**40")
        if last_now is not None and now < last_now:
            raise ValueError("clock rollback refused on restore")
        state = copy.deepcopy(state)  # entrada nunca e mutada
        session = AurixSession.restore_state(
            state["session"], ledger=ledger, transports=transports,
            mobile=mobile, audit_capacity=audit_capacity)
        acl = DTNNode.restore_state(state["acl"], boundary=boundary,
                                    now=now, index=session.index)
        if acl.name != state["name"]:
            raise ValueError("host/acl name mismatch")
        brain = OfflineBrain.restore_state(
            state["brain"], index=session.index, arms=arms,
            sanitizer=sanitizer, model=model)
        # Consistencia cruzada: 'aplicada' exige o payload exato no
        # indice compartilhado (snapshot montado a mao nao inventa
        # aplicacao sem conteudo, nem conteudo divergente).
        for record in acl._store.values():
            if record["state"] == "revogada" and record["bundle"][
                    "payload"].get("revoked"):
                # Guarda tombstone: conteudo revogado nao pode
                # seguir no indice sem aplicada mais novo que ela
                # (entrada manual divergente e do operador).
                payload = record["bundle"]["payload"]
                entry = session.index.get(payload["source"],
                                          payload["id"])
                newer = any(
                    r["state"] == "aplicada" and r["bundle"]
                    ["created_at"] > record["bundle"]["created_at"]
                    and r["bundle"]["payload"]["source"]
                    == payload["source"] and r["bundle"]["payload"]
                    ["id"] == payload["id"]
                    for r in acl._store.values())
                revived = entry is not None and any(
                    r["state"] == "revogada" and not r["bundle"]
                    ["payload"].get("revoked") and r["bundle"]
                    ["payload"]["source"] == payload["source"]
                    and r["bundle"]["payload"]["id"] == payload["id"]
                    and entry["title"]
                    == r["bundle"]["payload"]["title"]
                    and entry["body"] == r["bundle"]["payload"]["body"]
                    and entry["links"]
                    == r["bundle"]["payload"]["links"]
                    for r in acl._store.values())
                if revived and not newer:
                    raise ValueError(
                        "revoked bundle still in shared index")
                continue
            if record["state"] != "aplicada":
                continue
            payload = record["bundle"]["payload"]
            entry = session.index.get(payload["source"],
                                      payload["id"])
            if entry is None or entry["title"] != payload["title"] \
                    or entry["body"] != payload["body"] \
                    or entry["links"] != payload["links"]:
                raise ValueError(
                    "applied bundle missing/divergent in shared index")
        # Cache/'aprendido' nao revive o que o indice ja nao serve:
        # contencao de retirado (revogada/substituida/despinada) ou
        # de aplicada alegada que nao sobreviveu sai antes de o
        # host existir; legitimo/manual/contido em aplicada fica.
        still = {r["bundle"]["payload"]["body"]
                 for r in acl._store.values()
                 if r["state"] == "aplicada"}
        still |= {t for r in acl._store.values()
                  if r["state"] == "aplicada"
                  and (t := _long_title(r["bundle"]["payload"]))}
        gone = {r["bundle"]["payload"]["body"]
                for r in acl._store.values()
                if r["state"] == "revogada"
                and not r["bundle"]["payload"].get("revoked")}
        gone |= {t for r in acl._store.values()
                 if r["bundle"]["payload"]["body"] in gone
                 and (t := _long_title(r["bundle"]["payload"]))}
        gone |= {rec["bundle"]["payload"]["body"]
                 for rec in state["acl"]["records"]
                 if isinstance(rec, dict)
                 and rec.get("state") == "aplicada"
                 and isinstance(rec.get("bundle"), dict)
                 and acl.state_of(rec["bundle"].get("bundle_id"))
                 != "aplicada"}
        gone |= {t for rec in state["acl"]["records"]
                 if isinstance(rec, dict)
                 and rec.get("state") == "aplicada"
                 and isinstance(rec.get("bundle"), dict)
                 and acl.state_of(rec["bundle"].get("bundle_id"))
                 != "aplicada"
                 and (t := _long_title(rec["bundle"]["payload"]))}
        retired = _retired_bodies_of(acl._store, still) | (gone - still)
        _purge_cache_matching(brain.cache, retired, still)
        _purge_learned_matching(
            session.index, retired, still,
            {(r["bundle"]["payload"]["source"],
              r["bundle"]["payload"]["id"])
             for r in acl._store.values()
             if r["state"] == "aplicada"})
        _purge_queue_matching(brain, retired, still)
        _purge_outbox_matching(session, retired, still)
        _purge_seen_matching(session, retired, still)
        for rec in state["acl"]["records"]:
            if not isinstance(rec, dict) \
                    or rec.get("state") != "aplicada" \
                    or not isinstance(rec.get("bundle"), dict) \
                    or acl.state_of(rec["bundle"].get("bundle_id")) \
                    == "aplicada":
                continue
            payload = rec["bundle"]["payload"]
            if payload["body"] in still:
                continue
            entry = session.index.get(payload["source"],
                                      payload["id"])
            if entry is not None and entry["title"] == payload["title"] \
                    and entry["body"] == payload["body"] \
                    and entry["links"] == payload["links"]:
                try:
                    session.index.remove(payload["source"],
                                         payload["id"])
                except (ValueError, AttributeError):
                    pass
        host = cls(session=session, acl=acl, brain=brain,
                   audit_capacity=audit_capacity)
        # Piso restaurado; snapshot antigo adota o now do restore.
        host._last_now = max(last_now or 0, now)
        return host
