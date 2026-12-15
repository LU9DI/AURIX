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
    "variable", "value", "directory", "under", "used", "using", "must",
    "only", "also", "from", "into", "over", "than", "then", "when",
    "forces", "force", "mode", "return", "returns", "contain", "contains",
    "does", "exist", "exists", "store", "stores", "which", "what",
    # Portuguese question scaffolding
    "onde", "qual", "quais", "como", "que", "está", "esta", "definido",
    "definida", "arquivo", "arquivos", "código", "codigo", "implementado",
    "implementada", "fica", "mostre", "explique", "descreva", "projeto",
    "repositório", "repositorio", "função", "funcao", "classe",
}
_CHANGE_VERBS = {
    "fix", "implement", "add", "create", "change", "modify", "refactor",
    "remove", "delete", "rename", "write", "build", "corrija", "corrigir",
    "implemente", "implementar", "adicione", "crie", "altere", "modifique",
    "remova", "apague", "renomeie", "escreva",
}
_MAX_SEARCHES = 5  # inspect+5 search+final <= max_steps 8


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
        results.append(part.split("\n\nContinue the task.", 1)[0].strip())
    return results


def _candidate_terms(task: str) -> list[str]:
    """Rank literal search terms: quoted > path > identifier > long word."""
    scored: dict[str, int] = {}

    def add(term: str, score: int) -> None:
        term = term.strip("`'\".,;:()[]{}")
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
    hits: list[dict[str, object]], terms: list[str]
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
        if path.endswith(_CODE_SUFFIXES):
            value += 20
        if path.startswith("tests/"):
            value -= 20
        if path.startswith("research/"):
            value -= 30
        if path.startswith("docs/") or path.endswith((".md", ".json")):
            value -= 25
        return value

    return sorted(hits, key=lambda hit: (-score(hit), str(hit["path"])))


class StructuredProvider:
    """Fixed inspect/search/read policy emitting Orchestrator JSON. No model."""

    name = "structured"

    def __init__(self) -> None:
        self._searched: dict[str, list[str]] = {}
        self._ast_queried: dict[str, list[str]] = {}
        self._lexical_searched: dict[str, list[str]] = {}
        self._repair: dict[str, dict[str, object]] = {}

    def generate(self, prompt: str, *, system: str = "") -> str:
        task = _task_text(prompt)
        results = _tool_results(prompt)
        if not results:
            # A prompt without tool results starts a new run of this task;
            # per-run search state must not leak across repetitions.
            self._searched[task] = []
            self._ast_queried[task] = []
            self._lexical_searched[task] = []
            self._repair[task] = {}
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
        definition_task = bool(
            re.search(r"\b(defined|definition|definido|definida)\b", task, re.IGNORECASE)
        )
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
            term for term in _candidate_terms(task) if term not in lexical
        ]
        definition_found = definition_task and any(
            _is_definition(hit, searched) for hit in hits)
        search_cap = 3 if definition_task else _MAX_SEARCHES
        if (not definition_found and lexical_terms
                and len(lexical) < search_cap):
            lexical.append(lexical_terms[0])
            if lexical_terms[0] not in searched:
                searched.append(lexical_terms[0])
            return self._tool_call(
                "search_text", {"query": lexical_terms[0], "limit": 60}
            )

        read_done = any('"start_line"' in result for result in results)
        if hits and definition_task and not read_done:
            first = _rank_hits(hits, searched)[0]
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
        wants_change = bool(
            {token.casefold() for token in re.findall(r"[A-Za-zÀ-ÿ]+", task)}
            & _CHANGE_VERBS
        )
        definition_task = bool(
            re.search(r"\b(defined|definition|definido|definida)\b", task, re.IGNORECASE)
        )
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
            ranked = _rank_hits(clean or hits, searched)
            # Multi-hop: guarantee the best hit per searched term is cited,
            # then fill with the overall ranking.
            ordered: list[dict[str, object]] = []
            term_counts = {t: sum(1 for h in ranked if h.get("_term") == t)
                           for t in searched}
            for term in sorted(searched, key=lambda t: term_counts[t]):
                for hit in ranked:
                    if term.casefold() in (
                            str(hit["path"]) + " "
                            + str(hit.get("text", ""))).casefold():
                        if hit not in ordered:
                            ordered.append(hit)
                        break
            ordered.extend(h for h in ranked if h not in ordered)
            seen: set[tuple[str, object]] = set()
            citations = []
            for hit in ordered:
                key = (str(hit["path"]), hit.get("line"))
                if key in seen:
                    continue
                seen.add(key)
                text = " ".join(str(hit.get("text", "")).split())[:200]
                citations.append(f"- {hit['path']}:{hit.get('line', '?')} — {text}")
                if len(citations) >= 10:
                    break
            message = (
                "Evidence found by deterministic lexical search for "
                + ", ".join(repr(term) for term in searched)
                + ":\n"
                + "\n".join(citations)
            )
            if wants_change:
                message += (
                    "\nThe structured CPU-only provider does not generate code "
                    "changes; use this evidence with a generation provider or "
                    "edit manually, then verify with the test suite."
                )
                return json.dumps(
                    {"status": "need_context", "message": message},
                    ensure_ascii=False,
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
