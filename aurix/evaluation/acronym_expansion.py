"""Pre-registered synthetic acronym-expansion fixture.

NEW synthetic data, generated deterministically here; the
spent NFCorpus/FiQA/ArguAna/SQuAD sets are not touched.
Arms over the same index (30 exact-context repeaters per
context bury the target under the relaxed baseline); every
acronym is defined by a document in the index itself, no
external dictionary:

- acronym (20): defining doc ``Expansion Words (ACR)``,
  target carries only the expansion + ``beneficio``, query
  ``ACR beneficio`` -- AND empty;
- expansion (20): target carries only ``ACR cadastro``,
  query is the expanded phrase + ``cadastro`` -- AND empty;
- correct (20): expanded phrase verbatim + ``beneficio``
  (AND non-empty -- identical to baseline);
- ambiguous (10): acronym declared with two different
  expansions -- identical, zero rescued;
- nonsense (20): invented acronym + real context --
  identical, zero rescued.

Gate frozen BEFORE first execution
(docs/ACRONYM_EXPANSION.md): acronym/expansion Recall@10
delta >= +0.50 vs relaxed baseline, one-sided paired sign
test p < 0.01 per arm, no baseline-only case,
correct/ambiguous/nonsense identical, rescue p95 < 80
ms/query.  Synthetic evidence only measures the mechanism;
promotion needs a real consenting corpus and Lucas's
decision.
"""

from __future__ import annotations

import itertools
import math
import time
from typing import Any

from aurix.acronym_expansion import search_acronym_expansion
from aurix.content_index import ContentIndex

_FIRST = ("instituto", "agencia", "fundo", "banco", "conselho",
          "secretaria", "departamento", "observatorio")
_SECOND = ("nacional", "federal", "central", "regional",
           "municipal", "estadual", "geral", "publico")
_THIRD = ("seguro", "credito", "saude", "educacao",
          "transporte", "habitacao", "pesquisa", "cultura")
# letter -> two different words with that initial, for the
# ambiguous arm (same acronym, two declared expansions).
_ALT = {
    "a": ("agencia", "arquivo"), "b": ("banco", "biblioteca"),
    "c": ("conselho", "camara"), "d": ("departamento", "diretoria"),
    "e": ("escritorio", "estacao"), "f": ("fundo", "fundacao"),
    "g": ("grupo", "gabinete"), "i": ("instituto", "inovacao"),
    "m": ("museu", "memorial"), "n": ("nucleo", "normativa"),
    "o": ("observatorio", "oficina"), "p": ("programa", "projeto"),
    "r": ("rede", "registro"), "s": ("secretaria", "servico"),
    "t": ("tribunal", "tesouro"),
}


def _combos(count: int, skip: set[str]) -> list[tuple[str, str]]:
    """(acronym, expansion) pairs, unique acronym + expansion."""
    out, seen_acr, seen_exp = [], set(skip), set()
    for words in itertools.product(_FIRST, _SECOND, _THIRD):
        acronym = "".join(w[0] for w in words).upper()
        expansion = " ".join(words)
        if acronym in seen_acr or expansion in seen_exp:
            continue
        seen_acr.add(acronym)
        seen_exp.add(expansion)
        out.append((acronym, expansion))
        if len(out) == count:
            return out
    raise AssertionError("fixture pools exhausted")


def build_fixture() -> tuple[ContentIndex, dict[str, list]]:
    index = ContentIndex()
    for ctx in ("beneficio", "cadastro"):
        for i in range(30):
            index.register("syn", f"repeater-{ctx}-{i}",
                           title=f"{ctx} {ctx} {ctx}",
                           body=f"{ctx} contexto geral")
    pairs = _combos(40, skip=set())
    arms: dict[str, list] = {"acronym": [], "expansion": [],
                             "correct": [], "ambiguous": [],
                             "nonsense": []}
    for i, (acronym, expansion) in enumerate(pairs):
        index.register("syn", f"def-{i}",
                       title=f"{expansion} ({acronym})",
                       body="definicao registro oficial")
        if i < 20:
            index.register("syn", f"acr-target-{i}",
                           title=f"{expansion} beneficio",
                           body=f"beneficio registro detalhe{i}")
            arms["acronym"].append(
                (f"{acronym.lower()} beneficio",
                 f"acr-target-{i}"))
            arms["correct"].append(
                (f"{expansion} beneficio", f"acr-target-{i}"))
        else:
            index.register("syn", f"exp-target-{i}",
                           title=f"{acronym} cadastro",
                           body=f"cadastro registro detalhe{i}")
            arms["expansion"].append(
                (f"{expansion} cadastro", f"exp-target-{i}"))
    used = {acr for acr, _exp in pairs}
    amb = []
    for letters in itertools.product(sorted(_ALT), repeat=3):
        acronym = "".join(letters).upper()
        if acronym in used or len(set(letters)) < 3:
            continue
        used.add(acronym)
        amb.append((acronym, letters))
        if len(amb) == 10:
            break
    for i, (acronym, letters) in enumerate(amb):
        exp_a = " ".join(_ALT[ch][0] for ch in letters)
        exp_b = " ".join(_ALT[ch][1] for ch in letters)
        index.register("syn", f"amb-def-a-{i}",
                       title=f"{exp_a} ({acronym})",
                       body="definicao registro oficial")
        index.register("syn", f"amb-def-b-{i}",
                       title=f"{exp_b} ({acronym})",
                       body="definicao registro oficial")
        index.register("syn", f"amb-target-{i}",
                       title=f"{exp_a} beneficio",
                       body=f"beneficio registro detalhe{i}")
        arms["ambiguous"].append(
            (f"{acronym.lower()} beneficio", None))
    arms["nonsense"] = [(f"zxqw{i} beneficio", None)
                        for i in range(20)]
    return index, arms


def _sign_p(only_rescue: int, only_baseline: int) -> float:
    n = only_rescue + only_baseline
    if n == 0:
        return 1.0
    return sum(math.comb(n, k)
               for k in range(only_rescue, n + 1)) / 2 ** n


def _identical(index: ContentIndex, query: str) -> bool:
    base = index.search(query, limit=10)
    hits = search_acronym_expansion(index, query, limit=10)
    stripped = [{k: v for k, v in h.items()
                 if k not in ("acronym_expansion",
                              "transformed_query")}
                for h in hits]
    return stripped == base and all(
        h["acronym_expansion"] is False for h in hits)


def evaluate() -> dict[str, Any]:
    index, arms = build_fixture()
    out: dict[str, Any] = {}
    latencies_ms: list[float] = []
    for arm in ("acronym", "expansion"):
        base_ok = rescue_ok = only_rescue = only_base = 0
        for query, target in arms[arm]:
            base = index.search(query, limit=10)
            start = time.perf_counter()
            hits = search_acronym_expansion(index, query, limit=10)
            latencies_ms.append(
                (time.perf_counter() - start) * 1000)
            b = target in {h["id"] for h in base}
            m = target in {h["id"] for h in hits}
            base_ok += b
            rescue_ok += m
            only_rescue += m and not b
            only_base += b and not m
        n = len(arms[arm])
        out[f"n_{arm}"] = n
        out[f"baseline_{arm}_recall_at_10"] = base_ok / n
        out[f"rescue_{arm}_recall_at_10"] = rescue_ok / n
        out[f"{arm}_delta"] = (rescue_ok - base_ok) / n
        out[f"{arm}_only_rescue"] = only_rescue
        out[f"{arm}_only_baseline"] = only_base
        out[f"{arm}_sign_test_p_one_sided"] = _sign_p(
            only_rescue, only_base)
    for arm in ("correct", "ambiguous", "nonsense"):
        out[f"n_{arm}"] = len(arms[arm])
        out[f"{arm}_identical"] = sum(
            _identical(index, query) for query, _t in arms[arm])
    latencies_ms.sort()
    out["rescue_p95_ms"] = latencies_ms[
        min(len(latencies_ms) - 1,
            int(math.ceil(0.95 * len(latencies_ms))) - 1)]
    return out
