"""Exact AND candidate intersection (opt-in shadow, 2026-12-17).

Bottleneck: ``ContentIndex._ranked`` builds the AND candidate
set as ``keys = set(min(postings, key=len))`` followed by
``keys &= set(p)`` for *every* posting, so it materialises a
set per query term -- including the largest posting, and the
smallest one twice.  Work and transient memory are O(sum of
document frequencies), not O(smallest df): one rare term plus
two common ones (df 100 + 30,000 + 30,000) materialises
60,200 entries to return at most 100 keys.  #177 bounded the
top-k selection and #178/#179/#181 attacked the OR fallback;
the AND intersection itself was never measured.

This module is the measurable, opt-in alternative, NOT wired
into ``search``: the default path is byte-identical and
nothing here changes ranking, candidates or promotion.  Two
exact strategies over the same postings:

- ``"set"``: replication of the current code (materialise
  ``set(p)`` per posting, ``&=``), kept as the paired arm.
- ``"probe"``: iterate the smallest posting's keys and test
  membership in the others (ascending df, short-circuit on
  first miss).  Work is at most ``min_df * (unique_terms - 1)``
  hash lookups and no posting is materialised.
- ``"adaptive"`` (default here): probe only when the measured
  cost model says it wins, ``sum_df >= 6 * min_df *
  (unique_terms - 1)``; otherwise the C set arm, so flat
  shapes do not regress into a Python loop (the #181 WAND
  lesson: exact but slower on flat scores).

Duplicate postings (the same mapping object repeated, which
is what duplicate query terms produce in ``_ranked``) are
deduplicated by identity for the intersection only: the
candidate *set* is unchanged, while duplicate-term scoring
stays exactly where it is today, in ``search``.  An empty
posting short-circuits to an empty result with zero
materialisation, and ``exclude`` keys are removed from the
result exactly as ``_ranked`` does after intersecting.

Measured (synthetic, local, tuple ``(source, id)`` keys as in
``ContentIndex``; docs/AND_INTERSECTION.md): df
100+30,000+30,000 set 2.426 ms vs probe 0.029 ms (84x,
60,200 entries materialised vs 200 lookups); flat
30,000x3 adaptive keeps the set arm (probe 1.14x there, but
0.26-0.82x on flat small-int shapes, so no unconditional
switch).  No spent holdout (NFCorpus/FiQA/ArguAna/SQuAD) was
touched; wiring into ``search`` is a default-path change and
needs Lucas's decision even though the result is exact.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable, Mapping, Sequence
from typing import Any

# Probe wins when sum_df >= _PROBE_RATIO * min_df * (terms - 1)
# on the measured shapes (docs/AND_INTERSECTION.md): ratio 6.5
# probed 1.66x faster, ratio 3.5 was ~parity (1.06x) and flat
# ratio <= 2 probed slower, so 6 is the conservative switch.
_PROBE_RATIO = 6
_STRATEGIES = ("adaptive", "probe", "set")


def _unique_postings(postings):
    """Postings deduplicated by identity, ascending df."""
    seen: set[int] = set()
    unique = []
    for posting in postings:
        if id(posting) not in seen:
            seen.add(id(posting))
            unique.append(posting)
    unique.sort(key=len)  # stable: query order breaks df ties
    return unique


def choose_strategy(postings: Sequence[Mapping[Hashable, Any]]) -> str:
    """Cost-model choice (``"probe"``/``"set"``) for postings.

    Pure function of the document frequencies, so the choice
    is deterministic and testable without timing.  Empty or
    single-unique-posting inputs report ``"probe"``: both are
    handled without materialising any posting.
    """
    unique = _unique_postings(postings)
    if len(unique) <= 1 or not unique[0]:
        return "probe"
    sum_df = sum(len(p) for p in unique)
    probe_work = len(unique[0]) * (len(unique) - 1)
    return "probe" if sum_df >= _PROBE_RATIO * probe_work else "set"


def intersect_postings(
    postings: Sequence[Mapping[Hashable, Any]],
    *,
    strategy: str = "adaptive",
    exclude: Iterable[Hashable] = (),
) -> dict[str, Any]:
    """Exact AND candidate keys for ``postings``, with work stats.

    Returns ``keys`` (frozenset, ``exclude`` removed -- the
    same set ``_ranked`` scores today), the ``strategy`` that
    actually ran, deterministic work counters
    (``entries_materialised`` for the set arm, ``lookups`` for
    the probe arm; the other is 0), ``unique_terms`` after
    identity dedupe and the sorted ``dfs``.
    """
    if strategy not in _STRATEGIES:
        raise ValueError(f"strategy must be one of {_STRATEGIES}")
    excluded = frozenset(exclude)
    unique = _unique_postings(postings)
    dfs = [len(p) for p in unique]
    result: dict[str, Any] = {
        "keys": frozenset(),
        "strategy": "probe",
        "entries_materialised": 0,
        "lookups": 0,
        "unique_terms": len(unique),
        "dfs": dfs,
    }
    if not unique or not unique[0]:
        return result
    if len(unique) == 1:
        result["keys"] = frozenset(unique[0]) - excluded
        return result
    chosen = choose_strategy(postings) if strategy == "adaptive" \
        else strategy
    result["strategy"] = chosen
    if chosen == "set":
        # Replication of _ranked, duplicates included, so the
        # paired arm measures today's code, not a strawman:
        # set(min) then &= set(p) for every posting occurrence.
        keys = set(min(postings, key=len))
        materialised = len(keys)
        for posting in postings:
            keys &= set(posting)
            materialised += len(posting)
        result["entries_materialised"] = materialised
    else:
        smallest, others = unique[0], unique[1:]
        lookups = 0
        keys = set()
        for key in smallest:
            for posting in others:
                lookups += 1
                if key not in posting:
                    break
            else:
                keys.add(key)
        result["lookups"] = lookups
    result["keys"] = frozenset(keys) - excluded
    return result
