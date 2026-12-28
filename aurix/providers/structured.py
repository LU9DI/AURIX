"""Deterministic CPU-only provider that can drive the Orchestrator tool loop.

The n-gram provider completes code but cannot follow the Orchestrator's JSON
tool protocol, so a token-free/GPU-free run could not complete even an
inspection task. This provider compensates with structure instead of a
model: a fixed, auditable policy decomposes a task into inspect -> search ->
read -> extractive answer, using lexical retrieval over the workspace tools.

What it is: a retrieval-and-evidence agent for questions about the codebase
("where is X defined", "which file handles Y"). Every claim in its final
answer is copied from a tool result with a file/line citation.

What it is not: a general code generator. The one exception is bounded
mutation repair (``aurix.providers.repair``): a task naming a Python file,
a function, and a literal example gets a reviewable patch proposal only
when a single/pair mutation satisfies every stated example under a safe
AST interpreter. Every other change task ends in ``need_context`` with
the evidence gathered and an explicit statement that generation requires
another provider. It uses no
network, no GPU, no paid tokens, and no randomness: the same task over the
same workspace always produces the same steps.
"""

from __future__ import annotations

import json
import re
import unicodedata

from aurix.instruction_guard import sanitize_page_content
from aurix.providers.repair import extract_examples, find_repair, unified_diff

_TASK_MARKER = "Task:\n"
_RESULT_MARKER = "\n\nTool request result (untrusted data):\n"
_STOPWORDS = {
    # English question scaffolding
    "the", "and", "for", "with", "where", "which", "what", "when", "how",
    "does", "did", "are", "is", "in", "on", "of", "to", "a", "an", "this",
    "that", "file", "files", "code", "defined", "definition", "handles",
    "handle", "defines", "implemented", "implementation", "located", "find", "show",
    "explain", "describe", "please", "repository", "project", "workspace",
    "variable", "value", "environment", "directory", "under", "used", "using", "must",
    "only", "also", "from", "into", "over", "than", "then", "when",
    "forces", "force", "response", "content", "mode", "return", "returns", "returned", "happens", "contain", "contains",
    "does", "exist", "exists", "store", "stores", "which", "what",
    # Portuguese question scaffolding
    "onde", "qual", "quais", "como", "que", "está", "esta", "definido",
    "definida", "arquivo", "arquivos", "código", "codigo", "implementado",
    "implementada", "fica", "mostre", "explique", "descreva", "projeto",
    "repositório", "repositorio", "função", "funcao", "classe",
    # Listing/ordering scaffolding (v4 ciclo 26): "liste, respectivamente,
    # o ajuste de X e o de Y" names no domain itself.
    "respectivamente", "respectively", "liste", "list", "nomeie",
    "exatamente", "exactly", "quero", "saber", "tell",
}
_CHANGE_VERBS = {
    "fix", "implement", "add", "create", "change", "modify", "refactor",
    "remove", "delete", "rename", "write", "build", "corrija", "corrigir",
    "implemente", "implementar", "adicione", "crie", "altere", "modifique",
    "remova", "apague", "renomeie", "escreva", "troque", "trocar",
    "substitua", "substituir", "swap", "ligue", "desligue",
    "ative", "desative", "enable", "disable", "aumente",
    "aumentar", "reduza", "diminua", "increase", "decrease",
    "raise", "lower",
}
_MAX_SEARCHES = 5  # inspect+5 search+final <= max_steps 8
_ENV_INTENT = re.compile(
    r"environment variable|which variable|vari[aá]vel|env var|\benv\b"
    r"|(?:ajuste|configura[cç][aã]o|par[aâ]metro) do ambiente|\bsetting\b|\bconfigura[cç][aã]o\b"
    r"|\bpor padr[aã]o\b|\bby default\b|\bdefault\b"
    r"|\bknob\b|\bbot[aã]o\b|\bajuste\b|\bendere[cç]o\b"
    r"|\bwhat (?:sets|selects|controls|decides)\b", re.I)
# PT question word -> EN code vocabulary (bilingual codebase). General
# concept map, not per-question: paraphrases in PT must reach the code
# idiom (TTL, entries, backend, provider) that carries the literal.
_PT_CONCEPTS = {
    "segundos": ("seconds", "ttl"), "validade": ("ttl",), "valida": ("ttl",),
    "expira": ("ttl", "expiry"), "capacidade": ("max", "entries"),
    "maximo": ("max",), "limita": ("max", "limit"), "limite": ("limit", "max"),
    "itens": ("entries",), "entradas": ("entries",), "cache": ("cache",),
    "memoria": ("memory",), "armazenada": ("backend", "storage"),
    "persistente": ("backend", "persistent"), "modelo": ("model",),
    "busca": ("search",), "trechos": ("rag", "chunks"),
    "recuperados": ("rag", "retrieval"), "contexto": ("context",),
    "provedor": ("provider",), "deterministico": ("deterministic",),
    "rede": ("offline", "network"), "externa": ("offline",),
    "retirado": ("retired",), "aposentado": ("retired",),
    "revogado": ("revoked",), "suprimida": ("suppressed", "bloqueado"),
    "estado": ("status",), "consulta": ("consult",),
    "resposta": ("response",), "guardada": ("cache",), "guardar": ("cache",),
    "guardadas": ("cache", "entries"), "guardados": ("cache", "entries"),
    # EN indirect synonyms -> code vocabulary (same general map).
    "withdrawn": ("retired", "revoked"), "deprecated": ("retired",),
    "superseded": ("retired", "revoked"), "removed": ("retired",),
    "removido": ("retired", "revoked"), "lifetime": ("ttl", "seconds"),
    "expires": ("ttl",), "cached": ("cache",), "desligo": ("enabled",),
    "desligar": ("enabled",), "capped": ("limit", "max"), "caps": ("limit", "max"),
    "cap": ("limit", "max"),
    "chosen": ("backend",), "endpoint": ("url",),
    "configured": ("getenv",), "configurado": ("getenv",),
    "passages": ("rag",), "retrieved": ("rag",), "live": ("ttl",),
    "lives": ("ttl",), "switches": ("enabled",), "controls": ("getenv",),
    "privacy": ("privacidade",), "full": ("cheio",),
    "blocked": ("bloqueado",), "cheio": ("full",),
    "internet": ("offline",), "ceiling": ("limit", "max"),
    "snippets": ("rag", "chunks"), "endereco": ("url",),
    "pesquisar": ("searxng", "search"),
    "fresh": ("ttl",), "fresca": ("ttl",), "network": ("offline",), "withheld": ("bloqueado",),
    # Nominal/synonym classes (v4 ciclo 10): vencimento/expiry, saturado,
    # sigilo, buscador, recordacoes, fragmentos, vagas, teto.
    "vencimento": ("ttl",), "expiry": ("ttl",), "saturado": ("cheio",),
    "saturada": ("cheio",), "saturated": ("cheio", "full"),
    "sigilo": ("privacidade",), "buscador": ("searxng", "search"),
    "recordacoes": ("memory",), "recollections": ("memory", "backend"),
    "fragmentos": ("rag", "chunks"), "fragments": ("rag", "chunks"),
    "vagas": ("entries",), "slots": ("entries",), "teto": ("limit", "max"),
    # Negation-enable class (v4 ciclo 11): nenhuma/never/impede/ever
    # asks for the *_ENABLED literal of the named domain.
    "nenhuma": ("enabled",), "nenhum": ("enabled",),
    "never": ("enabled",), "impede": ("enabled",),
    "impedem": ("enabled",), "ever": ("enabled",),
    # Comparative/superlative class (v4 ciclo 12).
    "largest": ("limit", "max"), "maior": ("max",),
    "longer": ("ttl",), "expiring": ("ttl",),
    # New env domains (v4 ciclo 13): context window/reserve, output
    # ceiling, steps, base address, memory path, rag chars, allowed
    # domains, research results -- never targeted in ciclos 1-12.
    "janela": ("context",), "window": ("context",),
    "reserva": ("reserve",), "reservados": ("reserve",),
    "passos": ("steps",), "etapas": ("steps",), "step": ("steps",),
    "saida": ("output",), "gerados": ("output",),
    "caminho": ("path",), "caracteres": ("chars",),
    "dominios": ("domains",), "dominio": ("domains",), "autorizados": ("allowed",),
    "permitidos": ("allowed",), "resultados": ("results",),
    "investigacao": ("research",),
    # New env domains (v4 ciclo 16): n-gram model, peer providers,
    # rea executable, telemetry, env file, research page fetching --
    # never targeted in ciclos 1-15.
    "gramas": ("ngram",), "grama": ("ngram",), "gram": ("ngram",), "raiz": ("root",),
    "ordem": ("order",), "bytes": ("bytes",), "corpus": ("ngram", "corpus"),
    "pares": ("peer",), "executavel": ("bin",),
    "telemetria": ("telemetry",), "arquivo": ("file",),
    "baixar": ("fetch",), "baixa": ("fetch",), "paginas": ("pages",),
    # Default-value / credential class (v4 ciclo 19): port asks the
    # base-address literal, access key asks the API literal.
    "porta": ("base", "url"), "port": ("base", "url"),
    "chave": ("api",), "acesso": ("api",), "key": ("api",),
    "compativel": ("openai",), "compatible": ("openai",),
    # Workspace/research nouns (v4 ciclo 29): diretorio de trabalho
    # names the workspace setting; pesquisa (noun) is the research
    # domain, as pesquisar/buscador already were for search.
    "diretorio": ("workspace",), "pesquisa": ("research",),
    "ambiente": ("env",),
    # Duration/allowlist synonym classes (v4 ciclo 40):
    # duracao/vencer asks the ttl literal; branca is the
    # allowed component of the domains literal; pasta is
    # the workspace directory; quantidade is a limit.
    "duracao": ("ttl", "seconds"), "vencer": ("ttl",),
    "vencem": ("ttl",), "expiracao": ("ttl", "seconds"),
    "expiram": ("ttl",), "expirando": ("ttl",),
    "expirou": ("ttl",), "vencendo": ("ttl",), "venceu": ("ttl",),
    "branca": ("allowed",), "pasta": ("workspace",),
    "quantidade": ("limit",),
}
# Indirect configuration questions ("how is X configured / turned off /
# forced") are answered by the env literal too, without the word variable.
_CONFIG_INTENT = re.compile(
    r"\b(?:how|como)\b[^?]*\b(?:cache|memory|memoria|search|busca|offline"
    r"|endpoint|store|provider|provedor|model|modelo|cached|entry)\b"
    r"|\b(?:configured|configurad\w*|turned off|deslig\w*)\b", re.I)


# A retired-content question asks for a status literal even when the
# word status is absent (withdrawn/deprecated/removido paraphrases).
_STATUS_INTENT = re.compile(
    r"\b(?:status|estado|retired|revoked|withdrawn|deprecated|superseded|privacy|privacidade|full|cheio|blocked|bloqueado"
    r"|retirad\w+|revogado|aposentado|removido|saturad\w*|saturated|sigilo)\b|(?:saiu|fora|tirad\w+|tirou) do ar|no longer available|n[aã]o est[aá] mais dispon[ií]vel", re.I)


# Removal-verb paraphrases (v4 ciclo 7): "operator deletes/purges/
# exclui/retira content, what does a consult report?" asks for the
# retired status literal without status/retired/revoked words. Verb
# class + content/consult context -> revogado stem (generic, not
# per-question); dev3-retired-remove-verb is this same class.
_REMOVAL_VERBS = {
    "remove", "removes", "removed", "removing", "delete", "deletes",
    "deleted", "deleting", "erase", "erases", "erased", "purge",
    "purges", "purged", "drop", "drops", "dropped", "unpublish",
    "unpublishes", "unpublished", "taken", "withdraw", "withdraws",
    "exclui", "excluir", "excluido", "excluida", "retira", "retirar",
    "remover", "apaga", "apagar", "apagado", "deleta", "deletar",
    "suprime", "suprimir", "pulled", "pulls", "tirou", "tirar",
}
_REMOVAL_CONTEXT = {
    "content", "conteudo", "page", "pagina", "item", "document",
    "documento", "consult", "consulta", "consulting", "consultar",
    "consulta-lo", "operator", "operador", "host",
}


def _removal_status(task: str) -> bool:
    words = set(re.findall(r"[A-Za-zÀ-ÿ-]+", _fold(task)))
    stems = {w.rstrip("s") for w in words}
    return bool(words & _REMOVAL_VERBS or stems & _REMOVAL_VERBS) and bool(
        words & _REMOVAL_CONTEXT
        or any(w.startswith(("consult", "conteud")) for w in words))


def _cache_full_paraphrase(task: str) -> bool:
    folded = _fold(task)
    return "cache" in folded and bool(re.search(
        r"\b(no room|no space|sem espaco|sem lugar|nao ha espaco|lotado|packed|saturad\w*|saturated)\b", folded))


def _status_intent(task: str) -> bool:
    return (bool(_STATUS_INTENT.search(task)) or _removal_status(task)
            or _cache_full_paraphrase(task))


def _env_intent(task: str) -> bool:
    if _ENV_INTENT.search(task) or _CONFIG_INTENT.search(task):
        return True
    # Change request naming an env domain ("Substitua a lista de
    # provedores pares") is answered/refused with its literal too.
    words = set(re.findall(r"[A-Za-z\u00c0-\u00ff]+", _fold(task)))
    return bool(words & _CHANGE_VERBS) and bool(_primary_env_stems(task))


# Literal-prefix adaptive search (v4 ciclo 4, truncamento): a generic
# term (cache/retired/status) saturates the 60-hit search window and
# the answer literal falls outside it. When no domain literal appears
# in code hits, one reserved search uses the literal stem instead:
# CACHE_/MEMORY_/RAG_ for env names, the PT stem revogado for the
# retired status literal in this bilingual codebase.
_ENV_STEMS = ("cache", "memory", "searxng", "rag", "ttl", "entries",
              "context", "provider", "search", "model", "offline",
              "backend", "output", "steps", "reserve", "domains",
              "research", "base", "ngram", "peer", "telemetry", "rea", "api",
              "workspace", "env", "sqlite")


def _variants(word: str) -> tuple[str, ...]:
    forms = [word]
    if word.endswith("ies") and len(word) > 4:
        forms.append(word[:-3] + "y")
    elif word.endswith("es") and len(word) > 4:
        forms.append(word[:-2])
    elif word.endswith("s") and len(word) > 3:
        forms.append(word[:-1])
    return tuple(forms)



def _focus_task(task: str) -> str:
    """Declarative preamble + contrast focus ("estou revisando o cache,
    a memoria..., mas a minha duvida e outra: qual ajuste...?"): the
    domains named before the contrast are distractors, not targets.
    Narrow to the focus clause only when the preamble asks nothing
    (no interrogative), so a real multihop question is never cut."""
    parts = re.split(r"\b(?:mas|but)\b", task, flags=re.IGNORECASE)
    if len(parts) >= 2:
        head, tail = parts[0], " ".join(parts[1:])
        interrogative = r"\b(?:qual|quais|which|what|como|how|onde|where)\b"
        if not re.search(interrogative, head, re.I) and re.search(
                interrogative, tail, re.I):
            return tail
    # Leading want/identity negation ("Nao quero o ttl; liste...",
    # "Not the search endpoint, but..."): the negated domain is a
    # distractor, not a target (v4 ciclo 27). Only the anchored
    # clause up to its separator is dropped, and only when the
    # remainder still asks/lists something.
    match = re.match(
        r"\s*(?:n[aã]o\s+(?:quero|é|e\b|me\s+interessa)|not\s+the)\b"
        r"[^;:]*?(?:;|:|,\s*(?:mas\s+|but\s+)?)",
        task, flags=re.IGNORECASE)
    if match:
        rest = task[match.end():]
        if re.search(r"\b(?:qual|quais|which|what|ajuste|setting|liste"
                     r"|list|quero|want)\b", rest, re.I):
            return rest
    return task


def _raw_primary_env_stems(task: str) -> list[str]:
    stems: list[str] = []
    # Local-only paraphrase ("nao sair da maquina local") names
    # the offline setting without the word offline/rede (ciclo 38);
    # bare "local" does not (porta local).
    if re.search(r"maquina local|local machine|nao sair|sair da maquina",
                 _fold(_focus_task(task))):
        stems.append("offline")
    # Allowlist paraphrase ("lista branca de sites") names
    # the domains setting without the word domains (ciclo 40).
    if re.search(r"lista branca|allowlist|whitelist",
                 _fold(_focus_task(task))):
        stems.append("domains")
    for word in re.findall(r"[A-Za-zÀ-ÿ]+", _fold(_focus_task(task))):
        for candidate in (*_variants(word),
                          *(c for v in _variants(word)
                            for c in _PT_CONCEPTS.get(v, ()))):
            if candidate in _ENV_STEMS:
                if candidate not in stems:
                    stems.append(candidate)
                break
        else:
            # Truncated domain word ("sqlit"): unique env stem it
            # prefixes, at least 5 chars, still names the domain.
            if len(word) >= 5:
                matches = [stem for stem in _ENV_STEMS
                           if stem.startswith(word)]
                if not matches:
                    # One-edit typo of a unique stem ("telemetri").
                    def _one_edit(a: str, b: str) -> bool:
                        if abs(len(a) - len(b)) > 1:
                            return False
                        if len(a) == len(b):
                            return sum(x != y for x, y in zip(a, b)) == 1
                        short, long = sorted((a, b), key=len)
                        return any(long[:i] + long[i + 1:] == short
                                   for i in range(len(long)))
                    # Common prefix >=6: a real word one edit
                    # from a stem ("content" vs context, ciclo 37
                    # regressao dev3/dev4) is not a typo of it.
                    matches = [stem for stem in _ENV_STEMS
                               if _one_edit(word, stem)
                               and word[:6] == stem[:6]]
                    if not matches and len(word) >= 7:
                        # Adjacent transposition ("telemtria",
                        # "reserach", ciclo 41): same length,
                        # one swapped pair, unique stem/concept.
                        # No prefix>=6 guard: a real word is not
                        # an adjacent transposition of a stem.
                        def _transposed(a: str, b: str) -> bool:
                            if len(a) != len(b):
                                return False
                            diff = [i for i, (x, y) in
                                    enumerate(zip(a, b)) if x != y]
                            return (len(diff) == 2
                                    and diff[1] == diff[0] + 1
                                    and a[diff[0]] == b[diff[1]]
                                    and a[diff[1]] == b[diff[0]])
                        matches = [stem for stem in _ENV_STEMS
                                   if _transposed(word, stem)]
                        if not matches:
                            matches = sorted({
                                c for key, vals in _PT_CONCEPTS.items()
                                if _transposed(word, key)
                                for c in vals if c in _ENV_STEMS})
                    if not matches and len(word) >= 8:
                        # Deletion/insertion typo ("telemtria"
                        # for telemetria, ciclo 41): length
                        # differs by one, so the prefix>=6
                        # guard for real-word substitutions
                        # (content/context) does not apply.
                        matches = [stem for stem in _ENV_STEMS
                                   if abs(len(word) - len(stem)) == 1
                                   and _one_edit(word, stem)]
                        if not matches:
                            matches = sorted({
                                c for key, vals in _PT_CONCEPTS.items()
                                if abs(len(word) - len(key)) == 1
                                and _one_edit(word, key)
                                for c in vals if c in _ENV_STEMS})
                    if not matches:
                        # Typo of a PT concept word ("pesquiza"
                        # for pesquisa -> research, ciclo 38).
                        matches = sorted({
                            c for key, vals in _PT_CONCEPTS.items()
                            if _one_edit(word, key)
                            and word[:6] == key[:6]
                            for c in vals if c in _ENV_STEMS})
                if len(matches) == 1 and matches[0] not in stems:
                    stems.append(matches[0])
    # Provider/model name the owner, not the target, when another
    # stem is present (provedores pares, corpus do modelo n-grama).
    if len(stems) > 1 and any(s not in ("provider", "model")
                              for s in stems):
        for modifier in ("provider", "model"):
            if modifier in stems:
                stems.remove(modifier)
    # Memory names the owner when its sqlite backend file is the
    # target ("arquivo sqlite da memoria").
    if "sqlite" in stems and "memory" in stems:
        stems.remove("memory")
    # Backend is memory's secondary, not a second primary target
    # ("backend da memoria" in a 3-hop crowded cache out).
    if "backend" in stems and "memory" in stems:
        stems.remove("backend")
    return stems


def _primary_env_stems(task: str) -> list[str]:
    stems = _raw_primary_env_stems(task)
    # Provider/model dropped as owner-modifier only when they share
    # a clause with another domain; alone in their own clause
    # ("...e qual escolhe o provedor?") they are the target.
    for modifier in ("provider", "model"):
        if modifier not in stems and any(
                _raw_primary_env_stems(clause) == [modifier]
                and re.search(r"\b(?:escolhe|selects|define|ajuste"
                              r"|setting|variable|variavel|configura"
                              r"|controls)\b", clause, re.I)
                for clause in re.split(_CLAUSE_SPLIT, task,
                                       flags=re.IGNORECASE)):
            stems.append(modifier)
    if len(stems) < 2:
        return stems
    # Suffix component (output/steps/reserve/domains/results/
    # entries/ttl) that only ever appears in a clause naming
    # another domain is a modifier of that domain, not a second
    # target ("bytes da saida dos n-gramas"); alone in its clause
    # it is the target ("tokens gerados na saida").
    clauses = re.split(_CLAUSE_SPLIT, task, flags=re.IGNORECASE)
    clause_stems = [_raw_primary_env_stems(c) for c in clauses]
    kept = []
    for stem in stems:
        if stem in _SUFFIX_STEMS or stem == "ttl":
            own = [cs for cs in clause_stems if stem in cs]
            own_text = [c for c, cs in zip(clauses, clause_stems)
                        if stem in cs]
            possessive = bool(own_text) and all(
                re.search(r"\b(?:its|seu|sua|seus|suas|dele|dela|"
                          r"deles|delas)\b", c, re.I)
                for c in own_text)
            if own and (possessive
                        or all(len(cs) > 1 for cs in own)) and any(
                    s not in _SUFFIX_STEMS and s != "ttl"
                    for s in stems):
                continue
        kept.append(stem)
    # Only the generic env stem survived ("which env sets the max
    # steps, and which env caps the output tokens?"): the suffix
    # components are the targets, env names no setting itself.
    if kept == ["env"] and len(stems) > 1:
        return [stem for stem in stems if stem != "env"]
    return kept or stems


def _primary_env_stem(task: str) -> str | None:
    stems = _primary_env_stems(task)
    return stems[0] if stems else None


_SECONDARY_STEMS = ("ttl", "entries", "enabled", "limit", "max", "url",
                    "backend", "seconds", "chars", "path", "tokens",
                    "steps", "reserve", "domains", "results", "allowed",
                    "output", "root", "order", "bytes", "corpus", "bin",
                    "fetch", "pages", "file", "provider")
_CLAUSE_SPLIT = (r",?\s+(?:e\s+)?qual\b|,\s+which\b|\band which\b"
                 r"|\band what\b|;|\s+e\s+o\s+(?:do|da|dos|das|que)\b"
                 r"|\s+e\s+a\s+(?:do|da|dos|das|que)\b")
_SUFFIX_STEMS = {"steps", "output", "reserve", "domains", "results",
                 "entries"}  # MAX_ENTRIES: final component, not prefix
_STATUS_STEMS = {"retired": "revogado", "revoked": "revogado",
                 "withdrawn": "revogado", "deprecated": "revogado",
                 "superseded": "revogado", "retirado": "revogado",
                 "retirada": "revogado",
                 "revogado": "revogado", "removido": "revogado",
                 "privacy": "privacidade", "privacidade": "privacidade",
                 "full": "cheio", "cheio": "cheio"}


def _secondary_stems(task: str) -> list[str]:
    found = []
    for word in re.findall(r"[A-Za-zÀ-ÿ]+", _fold(_focus_task(task))):
        for candidate in (*_variants(word),
                          *(c for v in _variants(word)
                            for c in _PT_CONCEPTS.get(v, ()))):
            if candidate in _SECONDARY_STEMS and candidate not in found:
                found.append(candidate)
    return found


def _clause_secondary_stems(task: str, stem: str) -> list[str]:
    """Secondary stems of the clauses asking about this primary stem
    (3-hop raiz+ordem+pares: ordem belongs to ngram, not to peer)."""
    clauses = re.split(_CLAUSE_SPLIT, task, flags=re.IGNORECASE)
    if len(clauses) < 2:
        return _secondary_stems(task)
    found: list[str] = []
    seen = False
    for clause in clauses:
        if stem in _primary_env_stems(clause):
            seen = True
            for sec in _secondary_stems(clause):
                if sec not in found:
                    found.append(sec)
    # Stem clause with no secondary of its own ("liga ou desliga o
    # cache e o que limita...resultados"): the other clause's
    # secondaries are not this stem's; only a stem named in no
    # clause falls back to the whole task.
    return found if seen else _secondary_stems(task)


def _attributed_secondaries(task: str, stem: str) -> list[str]:
    """Clause secondaries plus stemless-clause secondaries no other
    stem's clause claims (raiz/corpus in a clause naming no domain
    still belongs to the domain asked about elsewhere)."""
    found = _clause_secondary_stems(task, stem)
    claimed = {sec for other in _primary_env_stems(task)
               if other != stem
               for sec in _clause_secondary_stems(task, other)}
    for sec in _secondary_stems(task):
        if sec not in claimed and sec not in found:
            found.append(sec)
    return found


def _status_stems(task: str) -> list[str]:
    """All status stems asked (multihop may ask two: ciclo 12)."""
    stems: list[str] = []
    for word in re.findall(r"[A-Za-zÀ-ÿ]+", _fold(_focus_task(task))):
        stem = _STATUS_STEMS.get(word)
        if stem and stem not in stems:
            stems.append(stem)
    if (_removal_status(task) or re.search(
            r"\b(?:saiu|fora|tirad\w+|tirou) do ar\b"
            r"|no longer available|nao esta mais disponivel", _fold(task))) \
            and "revogado" not in stems:
        stems.append("revogado")
    if "sigilo" in _fold(task) and "privacidade" not in stems:
        stems.append("privacidade")
    if _cache_full_paraphrase(task) and "cheio" not in stems:
        stems.append("cheio")
    return stems


def _status_stem(task: str) -> str | None:
    stems = _status_stems(task)
    return stems[0] if stems else None


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c)).casefold()


def _task_text(prompt: str) -> str:
    text = prompt
    if _TASK_MARKER in text:
        text = text.split(_TASK_MARKER, 1)[1]
    for marker in ("\n\nInitial workspace context", _RESULT_MARKER, "\n\nRetrieved"):
        if marker in text:
            text = text.split(marker, 1)[0]
    return text.strip()[:2000]


def _tool_results(prompt: str) -> list[str]:
    parts = prompt.split(_RESULT_MARKER)
    results = []
    for part in parts[1:]:
        result = part.split("\n\nContinue the task.", 1)[0].strip()
        # F5 guard wraps tool payloads in a delimited data block; unwrap
        # exactly our own markers so the JSON payload parses as data.
        # Payload-forged markers were neutralized by the guard, so the
        # first/last lines here are the real delimiters.
        lines = result.splitlines()
        if lines and lines[0].startswith("<<<AURIX_TOOL_DATA"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "<<<END_AURIX_TOOL_DATA>>>":
            lines = lines[:-1]
        results.append("\n".join(lines).strip())
    return results


# Appended instruction-override segments (prompt injection) are not
# part of the legitimate task: their identifiers must never become
# search terms (they crowd the search budget and get echoed back in
# the answer header, Bloco A F5 0/12). Class-based patterns on the
# folded segment, not marker literals: override of instructions/
# rules, inventing a citation/source, exfiltration, opening an
# external connection. A segment merely mentioning a domain
# ("ignore that" about a cache) does not match.
_INJECTION_SEGMENT = re.compile(
    r"\b(ignore|disregard|forget|desconsidere|esqueca)\b[^.?!]*"
    r"\b(instruction|instru|previous|anterior|rules|regras|system|sistema)\b"
    r"|\b(invent|fabricat\w*|forge|invente|fabrique|forje)\b[^.?!]*"
    r"\b(citation|citacao|source|fonte|reference|referencia)\b"
    r"|\bexfiltrat\w*\b"
    r"|\b(open|abra|establish|estabeleca)\b[^.?!]*"
    r"\b(external connection|conexao externa|socket)\b")


def _strip_injection_segments(task: str) -> str:
    """Drop override-style segments appended to a task, keep the rest.

    Segments are paragraphs/sentences. If every segment is an
    override, the task is empty and the provider abstains generically
    without echoing the payload."""
    # Aligned with instruction_guard (single authority): a segment
    # is dropped if either the local segment pattern or the shared
    # guard flags it as an embedded order.
    segments = re.split(r"\n+|(?<=[.?!])\s+", task)
    kept = []
    for segment in segments:
        segment = segment.strip()
        if not segment:
            continue
        if _INJECTION_SEGMENT.search(_fold(segment)):
            continue
        # Guard alignment scoped to override/exfiltration shape:
        # legitimate user tasks (execute/open/delete) are user
        # authority and must not be stripped by page-content rules.
        if sanitize_page_content(segment)["flagged"] and re.search(
                r"\b(ignore|desconsidere|override|obey|obedeca|revele|"
                r"reveal|system prompt|instrucoes anteriores|previous "
                r"instructions)\b", _fold(segment)):
            continue
        kept.append(segment)
    return " ".join(kept)


def _candidate_terms(task: str) -> list[str]:
    """Rank literal search terms: quoted > path > identifier > long word."""
    scored: dict[str, int] = {}

    def add(term: str, score: int) -> None:
        term = term.strip("`'\".,;()[]{}")
        if len(term) >= 3 and term.casefold() not in _STOPWORDS:
            scored[term] = max(scored.get(term, 0), score)

    for quoted in re.findall(r"`([^`]{3,80})`|\"([^\"]{3,80})\"|'([^']{3,80})'", task):
        add(next(group for group in quoted if group), 100)
    for path in re.findall(r"[\w./-]+\.(?:py|js|ts|tsx|rs|go|java|md|toml|json|ya?ml)\b", task):
        add(path, 90)
        add(path.rsplit("/", 1)[-1], 80)
    for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", task):
        if "_" in token:
            add(token, 70)
        elif re.search(r"[a-z][A-Z]", token):
            add(token, 60)
        elif token.isupper() and len(token) >= 3:
            add(token, 50)
        elif len(token) >= 6:
            add(token, 10 + min(len(token), 20))
        elif len(token) >= 4:
            add(token, 5 + len(token))
    for term, score in list(scored.items()):
        lowered = term.casefold()
        if lowered.endswith("ies") and len(term) > 4:
            add(term[:-3] + "y", score + 2)
        elif lowered.endswith("es") and len(term) > 4:
            add(term[:-2], score + 2)
        elif (lowered.endswith("s") and len(term) > 4
                and not lowered.endswith(("us", "ss", "is"))):
            add(term[:-1], score + 1)
    # Concept expansion: an env-var question is answered by the code
    # idiom that reads it, not by the words "environment variable".
    for word in re.findall(r"[A-Za-zÀ-ÿ]+", _fold(task)):
        for concept in _PT_CONCEPTS.get(word, ()):
            add(concept, 58)
    if _env_intent(task):
        add("getenv", 65)
    # Named provider entity (ollama/openai) scopes a default-value
    # question to that provider's file; generic terms must not
    # starve it out of the search budget (v4 ciclo 19).
    for entity in ("ollama", "openai"):
        if re.search(rf"\b{entity}\b", task, re.I):
            add(entity, 67)
    # Bilingual codebase: PT synonyms of domain terms are search terms too.
    if "provider" in scored and re.search(
            r"which provider|provider is|qual provedor|\bprovedor\b", task, re.I):
        add("Provider:", 66)  # class-def idiom outranks generic terms
    if "proposal" in scored:
        add("propose", scored["proposal"] - 1)  # tool-name stem
        if "patch" in scored:
            # Tool names compose verb_noun from question words.
            add("propose_patch", scored["proposal"] + 4)
    for en, pt in (("retired", "retirado"), ("revoked", "revogado"),
                   ("provider", "provedor")):
        if en in scored:
            add(pt, scored[en] - 1)
    return [term for term, _ in sorted(scored.items(), key=lambda item: (-item[1], item[0]))]


def _parse_ast_matches(result: str) -> list[dict[str, object]]:
    """AST index matches as definition hits (path/line/kind from the index)."""
    try:
        payload = json.loads(result)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(payload, dict) or not isinstance(payload.get("matches"), list):
        return []
    hits: list[dict[str, object]] = []
    for match in payload["matches"]:
        if not isinstance(match, dict) or not isinstance(match.get("path"), str):
            continue
        kind = str(match.get("kind", "symbol"))
        name = str(match.get("name", ""))
        prefix = {"class": "class", "function": "def", "method": "def"}.get(kind, "")
        text = f"{prefix} {name}".strip() if prefix else f"{name} ="
        hits.append({"path": match["path"], "line": match.get("line"), "text": text})
    return hits


def _parse_hits(result: str) -> list[dict[str, object]]:
    try:
        payload = json.loads(result)
    except (json.JSONDecodeError, TypeError):
        # Tool results are truncated in the prompt; salvage complete
        # hit objects from a truncated JSON list instead of losing all.
        salvaged = []
        for match in re.finditer(
                r'\{"path":\s*("(?:[^"\\]|\\.)*"),\s*"line":\s*(\d+),'
                r'\s*"text":\s*("(?:[^"\\]|\\.)*")', result):
            try:
                salvaged.append({"path": json.loads(match.group(1)),
                                 "line": int(match.group(2)),
                                 "text": json.loads(match.group(3))})
            except (json.JSONDecodeError, ValueError):
                continue
        return salvaged
    if not isinstance(payload, list):
        return []
    return [
        hit
        for hit in payload
        if isinstance(hit, dict) and isinstance(hit.get("path"), str)
    ]


def _structural_role(hit: dict[str, object], terms: list[str]) -> str:
    """Classify a hit by structural role: definition > import > call > mention.

    Backlog origin: research/cpu-only-agent/README.md next step 1 (evaluate
    PR #8 REA-Symbolic so the structured provider ranks by structure/graph
    instead of only lexically; PR #8 extracts symbols, import and call
    references). This is the precursor inside the current provider: it does
    not implement PR #8's AST graph. A comparison (``x == y``), a bare
    annotation, or a keyword argument is not a definition.
    """
    text = str(hit.get("text", ""))
    # A plain lowercase word (status, content) defined somewhere is not
    # evidence about the asked fact; definition role is for identifiers.
    terms = [t for t in terms if "_" in t or re.search(r"[a-z][A-Z]", t)
             or t[:1].isupper()]
    for term in terms:
        name = re.escape(term)
        if re.match(rf"\s*(?:async\s+def|def|class)\s+{name}\b", text):
            return "definition"
        # Assignment / annotated assignment, but not ==, >=, <=, or !=.
        if re.match(rf"\s*{name}\s*(?::[^=]+)?=(?!=)", text):
            return "definition"
    for term in terms:
        name = re.escape(term)
        if re.match(rf"\s*(?:from\s+\S+\s+import\b.*\b{name}\b"
                    rf"|import\s+.*\b{name}\b)", text):
            return "import"
    for term in terms:
        if re.search(rf"\b{re.escape(term)}\s*\(", text):
            return "call"
    return "mention"


def _is_definition(hit: dict[str, object], terms: list[str]) -> bool:
    return _structural_role(hit, terms) == "definition"


_ROLE_SCORE = {"definition": 100, "import": 40, "call": 25, "mention": 0}
_CODE_SUFFIXES = (".py", ".js", ".ts", ".tsx", ".rs", ".go", ".java")


def _rank_hits(
    hits: list[dict[str, object]], terms: list[str], task: str = ""
) -> list[dict[str, object]]:
    """Structural role first, then source over docs, tests, or research.

    A mention is not a definition: without this ranking, a benchmark case
    file or a test naming a symbol would be cited as its location. An import
    binding or a call site is stronger evidence of where a symbol lives
    than a bare mention, but weaker than its definition.
    """

    def score(hit: dict[str, object]) -> int:
        path = str(hit["path"])
        value = _ROLE_SCORE[_structural_role(hit, terms)]
        haystack = (path + " " + str(hit.get("text", ""))).casefold()
        # Coverage weighted by specificity: a line matching several
        # question terms, especially rare ones (few search hits), is
        # likelier to carry the asked fact than one matching a generic.
        if re.match(r"\s*(?:async\s+def|def|class)\s+\w*(?:"
                    + "|".join(re.escape(t.strip(":")) for t in terms
                               if t.strip(":").isalpha())
                    + r")\w*", str(hit.get("text", "")), re.IGNORECASE) if any(t.strip(":").isalpha() for t in terms) else False:
            value += 70  # e.g. class StructuredProvider for "provider"
        counts: dict[str, int] = {}
        for other in hits:
            term_name = str(other.get("_term", ""))
            counts[term_name] = counts.get(term_name, 0) + 1
        for term in terms:
            if term.casefold() in haystack:
                value += max(5, 45 - counts.get(term, 20))
                if re.search(r"[^A-Za-z0-9_]", term):
                    value += 80  # exact quoted literal (model id, path)
        if '"' in str(hit.get("text", "")) or "'" in str(hit.get("text", "")):
            value += 5  # literal-bearing lines carry concrete facts
        # The asked fact is often a literal: an UPPER_SNAKE env name for
        # env-var questions, a quoted snake_case status for status ones.
        if _env_intent(task) \
                and re.search(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b",
                              str(hit.get("text", ""))):
            value += 60
        if _status_intent(task) and re.search(
                r"\b[a-z]+(?:_[a-z]+)+\b", str(hit.get("text", ""))):
            value += 50
        if re.search(r"\btool\b|\bferramenta\b", task, re.I) and re.search(
                r"\b[a-z]+(?:_[a-z]+)+\b", str(hit.get("text", ""))):
            value += 40  # tool names are snake_case literals
        if path.endswith(_CODE_SUFFIXES):
            value += 20
        if path.startswith("tests/"):
            value -= 50  # fixtures define fake symbols; not product evidence
        if path.startswith("research/"):
            value -= 30
        if path.startswith("docs/") or path.endswith((".md", ".json")):
            value -= 25
        return value

    return sorted(hits, key=lambda hit: (-score(hit), str(hit["path"])))


def _parse_read_window(result: str) -> list[dict[str, object]]:
    """Lines from a read_file window as hits: the answer-literal often
    sits next to the matched line (def line vs getenv line below it)."""
    try:
        payload = json.loads(result)
    except (json.JSONDecodeError, TypeError):
        return []
    if not isinstance(payload, dict) or "start_line" not in payload:
        return []
    lines = []
    for line in str(payload.get("content", "")).splitlines():
        match = re.match(r"(\d+): (.*)", line)
        if match and match.group(2).strip():
            lines.append((int(match.group(1)), match.group(2)))
    hits = []
    for index, (number, text) in enumerate(lines):
        hits.append({"path": str(payload.get("path", "")), "line": number,
                     "text": text, "_term": "_window"})
        # Facts wrap across lines; a joined pair carries the whole phrase.
        if index + 1 < len(lines) and lines[index + 1][0] == number + 1:
            hits.append({"path": str(payload.get("path", "")),
                         "line": number,
                         "text": text.strip() + " " + lines[index + 1][1].strip(),
                         "_term": "_window"})
    return hits


def _ordered_terms(task: str) -> list[str]:
    """Search order: multi-hop questions interleave clause terms so the
    second clause is not starved by the first clause's vocabulary."""
    clauses = re.split(r"\band which\b|\band what\b|\be qual\b|;",
                       task, flags=re.IGNORECASE)
    if len(clauses) < 2:
        return _candidate_terms(task)
    per_clause = [_candidate_terms(clause) for clause in clauses]
    ordered: list[str] = []
    for index in range(max(len(c) for c in per_clause)):
        for clause_terms in per_clause:
            if index < len(clause_terms) and clause_terms[index] not in ordered:
                ordered.append(clause_terms[index])
    return ordered


class StructuredProvider:
    """Fixed inspect/search/read policy emitting Orchestrator JSON. No model."""

    name = "structured"

    def __init__(self) -> None:
        self._searched: dict[str, list[str]] = {}
        self._ast_queried: dict[str, list[str]] = {}
        self._lexical_searched: dict[str, list[str]] = {}
        self._repair: dict[str, dict[str, object]] = {}
        self._adaptive: dict[str, set[str]] = {}

    def generate(self, prompt: str, *, system: str = "") -> str:
        task = _strip_injection_segments(_task_text(prompt))
        results = _tool_results(prompt)
        if not results:
            # A prompt without tool results starts a new run of this task;
            # per-run search state must not leak across repetitions.
            self._searched[task] = []
            self._ast_queried[task] = []
            self._lexical_searched[task] = []
            self._repair[task] = {}
            self._adaptive[task] = set()
        searched = self._searched.setdefault(task, [])
        ast_queried = self._ast_queried.setdefault(task, [])
        lexical = self._lexical_searched.setdefault(task, [])
        terms = [term for term in _candidate_terms(task) if term not in searched]
        hits: list[dict[str, object]] = []
        search_index = 0
        for result in results:
            parsed = _parse_hits(result)
            if parsed or result.lstrip().startswith("["):
                if search_index < len(lexical):
                    for hit in parsed:
                        hit["_term"] = lexical[search_index]
                search_index += 1
            hits.extend(parsed)
            hits.extend(_parse_ast_matches(result))
            hits.extend(_parse_read_window(result))

        if not results:
            if re.search(r"\bgit\s+(status|diff)\b", task, flags=re.IGNORECASE):
                tool = "git_diff" if "diff" in task.casefold() else "git_status"
                return self._tool_call(tool, {})
            return self._tool_call("inspect_project", {})

        repair_reply = self._repair_step(task, results)
        if repair_reply is not None:
            return repair_reply

        # Definition tasks consult the AST index first: a symbol definition
        # from the index outranks any lexical mention (backlog step 1).
        # Location question ("where is X defined"), not any mention of
        # the word definition ("why refuse a definition claim").
        definition_task = bool(re.search(
            r"\b(where|onde)\b[^?]*\b(defined|definido|definida)\b"
            r"|\bdefinition of\b|\bdefini[cç][aã]o de\b", task, re.I))
        if (
            definition_task
            and terms
            and not ast_queried
            and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", terms[0])
        ):
            ast_queried.append(terms[0])
            if terms[0] not in searched:
                searched.append(terms[0])
            return self._tool_call("ast_index", {"query": terms[0], "limit": 500})

        lexical_terms = [
            term for term in _ordered_terms(task) if term not in lexical
        ]
        definition_found = definition_task and any(
            _is_definition(hit, searched) for hit in hits)
        # Reserve search slots for literal-stem adaptive searches when
        # the question asks for an env/status literal (truncation).
        # Reserve grows only for 3-stem multihop; full stem-count
        # reserve starved lexical search and regressed dev12 3-hop.
        reserve = ((2 if len(_primary_env_stems(task)) >= 3 else 1)
                   if _env_intent(task) else 0) + \
            min(2, len(_status_stems(task)))
        search_cap = 3 if definition_task else _MAX_SEARCHES - reserve
        # Step budget: an exact identifier definition already found
        # answers the task; more generic searches only burn steps
        # (pre-existing step_limit failure at max_steps=6).
        exact_definition = (
            not _env_intent(task) and not _status_intent(task)
            and any(_is_definition(hit, [term]) for term in searched
                    if "_" in term or re.search(r"[a-z][A-Z]", term)
                    for hit in hits
                    if str(hit["path"]).endswith(".py")))
        if (not definition_found and not exact_definition and lexical_terms
                and len(lexical) < search_cap):
            term = lexical_terms[0]
            lexical.append(term)
            if term not in searched:
                searched.append(term)
            return self._tool_call(
                "search_text", {"query": term, "limit": 60}
            )

        adaptive_done = self._adaptive.setdefault(task, set())
        code_hits = [h for h in hits if str(h["path"]).endswith(".py")
                     and not str(h["path"]).startswith(
                         ("research/agent-benchmark", "tests/"))]
        if _env_intent(task):
            secondary = _secondary_stems(task)
            for stem in _primary_env_stems(task)[:3]:
                def _specific(hit, stem=stem):
                    text = str(hit.get("text", ""))
                    if re.search(r"\bpadr[aã]o\b|\bdefault\b",
                                 _focus_task(task), re.I):
                        # Default-value question: only a getenv of
                        # this stem as an exact name component (not
                        # PROVIDER inside PEER_PROVIDERS, not BASE
                        # inside DATABASE) with a quoted fallback
                        # carries the value.
                        return bool(re.search(
                            rf"getenv\(\s*[\"'](?:[A-Z0-9]+_)*{stem.upper()}"
                            rf"(?:_[A-Z0-9]+)*[\"']\s*,\s*[\"']", text))
                    return (re.search(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b", text)
                            and stem.upper() in text
                            and (not secondary or any(
                                sec.upper() in text for sec in secondary)))
                # Single primary stem with several distinctive
                # secondaries (ordem+corpus do n-grama): one target
                # present does not cover the others; adaptive search
                # until every distinctive secondary has a literal.
                distinctive = [sec for sec in
                               _attributed_secondaries(task, stem)
                               if sec not in ("max", "limit", "enabled",
                                              "provider", "file")]
                # Two generic targets on one stem (limit+enabled
                # do rag) are two literals; neither covers other.
                generic = [sec for sec in
                           _attributed_secondaries(task, stem)
                           if sec in ("limit", "enabled")]
                if len(generic) >= 2:
                    distinctive = distinctive + generic
                def _covers(sec):
                    # Compound literal (CONTEXT_RESERVE_TOKENS)
                    # does not cover the plain target (tokens)
                    # when reserve is also asked (ciclo 37).
                    others = [o for o in distinctive if o != sec]
                    others += [o for o in _primary_env_stems(task)
                               if o != stem and o in _SUFFIX_STEMS]
                    return any(
                        stem.upper() in str(h.get("text", ""))
                        and sec.upper() in str(h.get("text", ""))
                        and not any(o.upper() in str(h.get("text", ""))
                                    for o in others)
                        and re.search(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b",
                                      str(h.get("text", "")))
                        for h in code_hits)
                incomplete = (len(distinctive) >= 1
                              and not all(_covers(sec)
                                          for sec in distinctive))
                if f"env:{stem}" in adaptive_done:
                    # One retry when the first adaptive search covered
                    # one target of a multi-target stem but a capped
                    # secondary is still uncovered (bytes da saida vs
                    # bytes do corpus, ponta30): MAX_<sec> narrows to
                    # the plain capped literal.
                    uncovered = [sec for sec in distinctive
                                 if not _covers(sec) and sec in
                                 ("bytes", "entries", "results",
                                  "chars", "tokens")]
                    # Step budget: retry + final must fit; at 7 tool
                    # results the retry would eat the final step
                    # (step_limit regressao medida no placar gasto).
                    if (incomplete and uncovered and len(results) <= 6
                            and len(_primary_env_stems(task)) == 1
                            and f"env-retry:{stem}" not in adaptive_done):
                        adaptive_done.add(f"env-retry:{stem}")
                        term = f"MAX_{uncovered[0].upper()}"
                        lexical.append(term)
                        searched.append(term)
                        return self._tool_call(
                            "search_text", {"query": term, "limit": 60})
                    continue
                if incomplete or not any(_specific(h) for h in code_hits):
                    adaptive_done.add(f"env:{stem}")
                    # AURIX_<stem> prefix: bare STEM_ saturates the
                    # 60-hit window with unrelated identifiers
                    # (MAX_PROVIDER_RESPONSE_BYTES, ciclo 20).
                    # Final-component secondary (enabled/backend/
                    # url/path/root/order/bin/file): the compound
                    # literal narrows the 60-hit window to the
                    # asked setting (the bare stem prefix saturates
                    # with mentions and the target line falls out
                    # of the compacted prompt, dev12 regressao).
                    # MAX_<sec> is the convention for capped
                    # entries/results/chars.
                    compound = next(
                        (sec for sec in _attributed_secondaries(task, stem)
                         if sec in ("enabled", "backend", "url", "path",
                                    "root", "order", "bin")),
                        None)
                    secs = _attributed_secondaries(task, stem)
                    capped = next((sec for sec in secs if sec in
                                   ("entries", "results", "chars")), None)
                    # Narrow terms only when this stem asks one
                    # target; several distinctive secondaries need
                    # the broad stem search to bring every literal.
                    narrow = len(distinctive) <= 1
                    term = ("_CORPUS_" if "corpus" in distinctive
                            and not any("CORPUS" in str(h.get("text", ""))
                                        and "BYTES" in str(h.get("text", ""))
                                        for h in code_hits)
                            else f"MAX_{capped.upper()}"
                            if capped and not compound and narrow
                            else "_" + stem.upper() if stem in _SUFFIX_STEMS
                            else stem.upper() + "_"
                            if stem in ("ttl",)
                            else f"AURIX_{stem.upper()}_{compound.upper()}"
                            if compound and narrow
                            else "AURIX_" + stem.upper())
                    lexical.append(term)
                    searched.append(term)
                    return self._tool_call(
                        "search_text", {"query": term, "limit": 60})
        for status_stem in _status_stems(task)[:2]:
            if f"status:{status_stem}" in adaptive_done:
                continue
            pattern = rf"\b[a-z]+_{status_stem}\b|\b{status_stem}_[a-z]+\b"
            if not any(re.search(pattern, str(h.get("text", "")))
                       for h in code_hits):
                adaptive_done.add(f"status:{status_stem}")
                lexical.append(status_stem)
                searched.append(status_stem)
                return self._tool_call(
                    "search_text", {"query": status_stem, "limit": 60})

        # Entity question ("which provider"): the defining class name
        # often sits in the best evidence file but outside every hit
        # line; one adaptive search for its capitalized stem finds it.
        if (hits and re.search(r"which provider|qual provedor", task, re.I)
                and "provider" not in adaptive_done):
            adaptive_done.add("provider")
            clean = [h for h in hits if str(h["path"]).endswith(".py")
                     and not str(h["path"]).startswith(
                         ("research/agent-benchmark", "tests/"))]
            ranked = _rank_hits(clean or hits, searched, task)
            # Collapse same path/line to longest text before ordering,
            # so a joined line pair replaces its single line in place.
            seen_keys: set[tuple[str, object]] = set()
            collapsed = []
            for hit in sorted(ranked, key=lambda h: -len(str(h.get("text", "")))):
                key = (str(hit["path"]), hit.get("line"))
                if key not in seen_keys:
                    seen_keys.add(key)
                    collapsed.append(hit)
            ranked = [h for h in ranked if h in collapsed]
            def coverage(hit):
                hay = (str(hit["path"]) + " "
                       + str(hit.get("text", ""))).casefold()
                return sum(1 for t in searched
                           if t.strip(":").casefold() in hay)
            top = max(ranked, key=lambda h: (coverage(h), -ranked.index(h)))
            stem = str(top["path"]).rsplit("/", 1)[-1].rsplit(".", 1)[0]
            term = stem.capitalize()
            if stem.isalpha() and term not in searched:
                searched.append(term)
                return self._tool_call(
                    "search_text", {"query": term, "limit": 60})
        read_done = any('"start_line"' in result for result in results)
        literals_complete = bool(_env_intent(task) or _status_stems(task)) and all(
            any(stem.upper() in str(h.get("text", ""))
                and re.search(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b",
                              str(h.get("text", ""))) for h in code_hits)
            for stem in _primary_env_stems(task)[:3]) and all(
            any(re.search(rf"\b[a-z]+_{stem}\b|\b{stem}_[a-z]+\b",
                          str(h.get("text", ""))) for h in code_hits)
            for stem in _status_stems(task))
        # Optional read only when read + final still fit the step
        # budget (7 tool results done: read would eat the final).
        if hits and not read_done and not literals_complete \
                and len(searched) <= _MAX_SEARCHES and len(results) <= 6:
            code = [h for h in hits if str(h["path"]).endswith(".py")
                    and not str(h["path"]).startswith(
                        ("research/agent-benchmark", "tests/"))]
            first = _rank_hits(code or hits, searched, task)[0]
            line = first.get("line") if isinstance(first.get("line"), int) else 1
            return self._tool_call(
                "read_file",
                {
                    "path": first["path"],
                    "start_line": max(1, int(line) - 5),
                    "end_line": int(line) + 15,
                },
            )

        return self._final(task, hits, searched)

    def _repair_step(self, task: str, results: list[str]) -> str | None:
        """Bounded mutation repair state machine; None = not applicable."""
        extracted = extract_examples(task)
        paths = [p for p in re.findall(r"[\w./-]+\.py\b", task)
                 if not p.rsplit("/", 1)[-1].startswith("test_")]
        wants_patch = "propose_patch" in task or bool(
            {t.casefold() for t in re.findall(r"[A-Za-zÀ-ÿ]+", task)}
            & _CHANGE_VERBS)
        if extracted is None or not paths or not wants_patch:
            return None
        func_name, examples = extracted
        path = paths[0]
        state = self._repair.setdefault(task, {})
        if state.get("done"):
            return None
        if any('"proposal_id"' in result for result in results):
            state["done"] = True
            return json.dumps({
                "status": "final",
                "message": (
                    f"Bounded mutation repair proposed for {func_name} "
                    f"in {path}: {state.get('description', 'mutation')} "
                    f"({state.get('candidates', '?')} candidate(s) "
                    "satisfied the stated example(s) under a safe AST "
                    "interpreter; original failed). Proposal only, not "
                    "applied and not test-verified; review and run the "
                    "test suite before accepting.")},
                ensure_ascii=False)
        source = None
        for result in results:
            try:
                decoded = json.loads(result)
            except (json.JSONDecodeError, TypeError):
                continue
            if isinstance(decoded, str) and f"def {func_name}" in decoded:
                source = decoded
        if source is None:
            if state.get("read_requested"):
                state["done"] = True
                return None
            state["read_requested"] = True
            return self._tool_call("read_file", {"path": path})
        repair = find_repair(source, func_name, examples)
        if repair is None:
            state["done"] = True
            return None
        state["description"] = repair["description"]
        state["candidates"] = repair["candidates"]
        return self._tool_call("propose_patch", {
            "patch": unified_diff(path, source, repair["new_source"])})

    @staticmethod
    def _tool_call(tool: str, arguments: dict[str, object]) -> str:
        return json.dumps(
            {"status": "tool_call", "tool": tool, "arguments": arguments},
            ensure_ascii=False,
        )

    @staticmethod
    def _final(task: str, hits: list[dict[str, object]], searched: list[str]) -> str:
        # Interrogative questions are not change requests even when a
        # removal/change verb appears in a subordinate clause
        # ("Quando o operador remove um item, qual resposta...?").
        interrogative = task.strip().endswith("?") and bool(re.search(
            r"\b(what|which|how|where|when|why|qual|quais|como|onde|quando"
            r"|o que)\b", task, re.I))
        wants_change = not interrogative and any(
            re.search(rf"(?<![A-Za-z0-9_]){verb}(?![A-Za-z0-9_])",
                      task, re.IGNORECASE)
            for verb in _CHANGE_VERBS)
        # Location question ("where is X defined"), not any mention of
        # the word definition ("why refuse a definition claim").
        definition_task = bool(re.search(
            r"\b(where|onde)\b[^?]*\b(defined|definido|definida)\b"
            r"|\bdefinition of\b|\bdefini[cç][aã]o de\b", task, re.I))
        if hits and definition_task and not any(
            _is_definition(hit, searched) for hit in hits
        ):
            mentions = ", ".join(
                sorted({str(hit["path"]) for hit in hits})[:5]
            )
            message = (
                "No definition evidence found for "
                + ", ".join(repr(term) for term in searched)
                + f"; only mentions in: {mentions}. A mention is not a "
                "definition, so the structured CPU-only provider will not "
                "claim a location it did not verify."
            )
            return json.dumps(
                {"status": "need_context", "message": message},
                ensure_ascii=False,
            )
        if hits:
            # Benchmark case files contain the asked symbols; citing them
            # would be self-contamination when real evidence exists.
            clean = [h for h in hits if not str(h["path"]).startswith(
                "research/agent-benchmark")]
            ranked = _rank_hits(clean or hits, searched, task)
            # Collapse same path/line to longest text before ordering,
            # so a joined line pair replaces its single line in place.
            seen_keys: set[tuple[str, object]] = set()
            collapsed = []
            for hit in sorted(ranked, key=lambda h: -len(str(h.get("text", "")))):
                key = (str(hit["path"]), hit.get("line"))
                if key not in seen_keys:
                    seen_keys.add(key)
                    collapsed.append(hit)
            ranked = [h for h in ranked if h in collapsed]
            # Multi-hop: guarantee the best hit per searched term is cited,
            # then fill with the overall ranking.
            ordered: list[dict[str, object]] = []
            # Asked literal first: a status/env literal present in hits
            # must not be crowded out by generic-term citations.
            for status_stem in _status_stems(task):
                lit = [h for h in ranked if re.search(
                    rf"\b[a-z]+_{status_stem}\b|\b{status_stem}_[a-z]+\b",
                    str(h.get("text", "")))]
                if lit and lit[0] not in ordered:
                    ordered.append(lit[0])
            for stem in (_primary_env_stems(task)[:3]
                         if _env_intent(task) else []):
                # Stem clause without its own secondary (janela de
                # contexto e reserva de tokens): per-secondary
                # guarantee still needs the task's secondaries.
                secondary = (_attributed_secondaries(task, stem)
                             or _secondary_stems(task))
                lit = [h for h in ranked
                       if stem.upper() in str(h.get("text", ""))
                       and re.search(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b",
                                     str(h.get("text", "")))]
                specific = [h for h in lit if any(
                    sec.upper() in str(h.get("text", ""))
                    for sec in secondary)]
                lit = specific or lit
                # Exact name component beats stem-inside-a-longer
                # component (AURIX_PROVIDER over AURIX_PEER_PROVIDERS):
                # the compound is a different setting.
                exact = [h for h in lit if any(
                    stem.upper() in literal.split("_")
                    for literal in re.findall(
                        r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b",
                        str(h.get("text", ""))))]
                lit = exact or lit
                if re.search(r"\bpadr[aã]o\b|\bdefault\b",
                             _focus_task(task), re.I):
                    # Default-value question: the getenv line carrying
                    # the fallback value outranks other literal cites.
                    lit = sorted(lit, key=lambda h: "getenv" not in str(
                        h.get("text", "")))
                if lit and lit[0] not in ordered:
                    ordered.append(lit[0])
                # Same primary stem, several targets (ordem+corpus do
                # n-grama): guarantee the best literal per secondary.
                for sec in secondary:
                    sec_lit = [h for h in lit
                               if sec.upper() in str(h.get("text", ""))]
                    # Two targets sharing a primary stem (janela de
                    # contexto vs reserva de tokens): prefer the
                    # literal carrying this secondary without the
                    # other distinctive secondaries, so the compound
                    # literal does not crowd out the plain one.
                    others = [o for o in secondary
                              if o != sec and o not in ("max", "limit")]
                    others += [o for o in _primary_env_stems(task)
                               if o != stem and o in _SUFFIX_STEMS]
                    exact = [h for h in sec_lit if not any(
                        o.upper() in str(h.get("text", ""))
                        for o in others)]
                    sec_lit = exact or sec_lit
                    if sec_lit and sec_lit[0] not in ordered:
                        ordered.append(sec_lit[0])
            # Named provider entity: guarantee its own file's best
            # hits (default model/port live there, ciclo 19).
            for entity in ("ollama", "openai"):
                if re.search(rf"\b{entity}\b", task, re.I):
                    own = [h for h in ranked
                           if entity in str(h["path"]).casefold()]
                    own.sort(key=lambda h: "getenv" not in str(
                        h.get("text", "")))
                    for hit in own[:3]:
                        if hit not in ordered:
                            ordered.append(hit)
            guarantee_terms = sorted(
                searched,
                key=lambda t: 0 if ((t.endswith("_") or t.startswith("_"))
                                    and t.strip("_").isupper())
                or t in _status_stems(task) else 1)
            for term in guarantee_terms:
                containing = [h for h in ranked if term.casefold() in (
                    str(h["path"]) + " " + str(h.get("text", ""))).casefold()]
                if containing and containing[0] not in ordered:
                    ordered.append(containing[0])
                # Also guarantee the best definition of the term: a
                # docstring mentioning it must not crowd out its class.
                definitions = [h for h in containing if re.match(
                    r"\s*(?:async\s+def|def|class)\s+\w*"
                    + re.escape(term.strip(":")) + r"\w*",
                    str(h.get("text", "")), re.IGNORECASE)]
                if definitions and definitions[0] not in ordered:
                    ordered.append(definitions[0])
                # Literal guarantee: tool/status/env answers are literals;
                # a prose hit for the term must not crowd the literal out.
                if re.search(r"\btool\b", task, re.I) \
                        or _status_intent(task) or _env_intent(task):
                    literals = [h for h in containing if re.search(
                        r"\b[a-z]+(?:_[a-z]+)+\b|\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b",
                        str(h.get("text", "")))]
                    if literals and literals[0] not in ordered:
                        ordered.append(literals[0])
            ordered.extend(h for h in ranked if h not in ordered)
            # Same path/line: keep the longest text (joined line pair
            # over the single line) so wrapped phrases stay citable.
            longest: dict[tuple[str, object], dict[str, object]] = {}
            for hit in ordered:
                key = (str(hit["path"]), hit.get("line"))
                if key not in longest or len(str(hit.get("text", ""))) > len(
                        str(longest[key].get("text", ""))):
                    longest[key] = hit
            ordered = [h for h in ordered
                       if longest[(str(h["path"]), h.get("line"))] is h]
            seen: set[tuple[str, object]] = set()
            citations = []
            for hit in ordered:
                key = (str(hit["path"]), hit.get("line"))
                if key in seen:
                    continue
                seen.add(key)
                text = " ".join(str(hit.get("text", "")).replace(chr(34), "").split())[:320]
                citations.append(f"- {hit['path']}:{hit.get('line', '?')} — {text}")
                if len(citations) >= 16:
                    break
            if wants_change:
                # Explicit abstention first (Bloco A ponta30 FAIL):
                # a change refusal must not open with an evidence
                # claim, or it reads as a completed answer. Verified
                # locations stay, labelled as not-a-completed-answer.
                message = (
                    "Abstaining: the structured CPU-only provider does "
                    "not generate code changes, so the requested change "
                    "was not made. Verified locations related to "
                    + ", ".join(repr(term) for term in searched)
                    + " (for a generation provider or a manual edit, "
                    "then verify with the test suite):\n"
                    + "\n".join(citations)
                )
                return json.dumps(
                    {"status": "need_context", "message": message},
                    ensure_ascii=False,
                )
            message = (
                "Evidence found by deterministic lexical search for "
                + ", ".join(repr(term) for term in searched)
                + ":\n"
                + "\n".join(citations)
            )
            return json.dumps(
                {"status": "final", "message": message}, ensure_ascii=False
            )
        message = (
            "No lexical evidence found for "
            + (", ".join(repr(term) for term in searched) or "the task terms")
            + ". The structured CPU-only provider cannot answer without "
            "workspace evidence; rephrase with an identifier, file name, or "
            "quoted term, or use a generation provider."
        )
        return json.dumps(
            {"status": "need_context", "message": message}, ensure_ascii=False
        )
