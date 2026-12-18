"""Deterministic fault injection for the content index (2026-12-17).

Synthetic, offline, self-contained: every scenario builds its own
``ContentIndex`` fixture, injects one declared fault (corrupt /
truncated / tampered import payloads, non-UTF-8-encodable text,
oversized and empty inputs, massive OOV, extreme duplicates,
partial in-memory index corruption, capacity and duplicate
refusals) and checks the fail-closed contract: a refused operation
mutates nothing, a degraded index answers with the live entries
only (never a crash, never a ghost hit), and repeated / reordered
queries stay byte-identical with no leakage between queries.

``evaluate()`` returns the evidence manifest: per-scenario
pass/fail plus the measured counts behind each verdict and a
SHA-256 over the canonical scenario results (timing excluded, so
the hash is reproducible across runs and machines).  The gate is
asserted in ``tests/test_fault_injection.py``; CI green is the
evidence.  No default, ranking or candidate mode changes here --
this harness only probes the existing paths, plus the two
fail-closed fixes it exposed (docs/FAULT_INJECTION.md).  The
spent NFCorpus/FiQA/ArguAna sets are not touched.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

from aurix.content_index import ContentIndex

_SURROGATE = "texto \ud800 quebrado"


def _fixture() -> ContentIndex:
    index = ContentIndex()
    index.register("web", "a1", title="Redes peer offline",
                   body="peer rede sincronizacao")
    index.register("web", "a2", title="Guia local",
                   body="peer offline guia")
    index.register("docs", "d1", title="Outro tema",
                   body="culinaria receita bolo")
    return index


def _refused(fn: Callable[[], Any]) -> bool:
    try:
        fn()
    except ValueError:
        return True
    return False


def _scenario(name: str, passed: bool,
              **metrics: Any) -> dict[str, Any]:
    return {"name": name, "passed": bool(passed), "metrics": metrics}


def _truncated_manifest() -> dict[str, Any]:
    index = _fixture()
    manifest = index.export_manifest()
    victim = _fixture()
    before = victim.entries()
    refused = _refused(
        lambda: victim.import_manifest(manifest[:len(manifest) // 2]))
    return _scenario("truncated_manifest", refused
                     and victim.entries() == before,
                     refused=refused, entries_after=len(victim))


def _corrupt_frame() -> dict[str, Any]:
    index = _fixture()
    for i in range(10):
        index.register("web", f"x{i}", title=f"T{i}",
                       body="conteudo repetido " * 20)
    frames = index.export_frames()
    bad = [frames[0].replace('"payload":"', '"payload":"Z', 1)] \
        + frames[1:]
    victim = ContentIndex()
    refused = _refused(lambda: victim.import_frames(bad))
    missing = _refused(lambda: victim.import_frames(frames[1:]))
    return _scenario("corrupt_and_missing_frames",
                     refused and missing and len(victim) == 0,
                     frames=len(frames), corrupt_refused=refused,
                     missing_refused=missing,
                     entries_after=len(victim))


def _tampered_saved_index() -> dict[str, Any]:
    index = _fixture()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "index.json"
        index.save_to(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        data["entries"][0]["body"] = "adulterado"
        path.write_text(json.dumps(data), encoding="utf-8")
        victim = _fixture()
        before = victim.entries()
        refused = _refused(lambda: victim.load_from(path))
        unchanged = victim.entries() == before
    return _scenario("tampered_saved_index", refused and unchanged,
                     refused=refused, unchanged=unchanged)


def _credential_manifest() -> dict[str, Any]:
    index = _fixture()
    evil = json.loads(index.export_manifest())
    evil["entries"][0]["token"] = "x"
    victim = ContentIndex()
    refused = _refused(
        lambda: victim.import_manifest(json.dumps(evil)))
    return _scenario("credential_manifest", refused
                     and len(victim) == 0,
                     refused=refused, entries_after=len(victim))


def _surrogate_register() -> dict[str, Any]:
    index = _fixture()
    before = index.entries()
    refused = _refused(lambda: index.register(
        "web", "bad", title="t", body=_SURROGATE))
    hits = index.search("peer offline")
    return _scenario("surrogate_register_atomic",
                     refused and index.entries() == before
                     and index.get("web", "bad") is None
                     and [h["id"] for h in hits] == ["a1", "a2"],
                     refused=refused, entries_after=len(index),
                     hits_after=len(hits))


def _surrogate_replace() -> dict[str, Any]:
    index = _fixture()
    before = index.entries()
    refused = _refused(lambda: index.replace(
        "web", "a1", title="t", body=_SURROGATE))
    hits = index.search("peer offline")
    return _scenario("surrogate_replace_atomic",
                     refused and index.entries() == before
                     and [h["id"] for h in hits] == ["a1", "a2"],
                     refused=refused, entries_after=len(index),
                     hits_after=len(hits))


def _surrogate_manifest_batch() -> dict[str, Any]:
    batch = {"version": 1, "entries": [
        {"source": "novo", "id": "n1", "title": "bom",
         "body": "conteudo bom", "links": []},
        {"source": "novo", "id": "n2", "title": "ruim",
         "body": _SURROGATE, "links": []}]}
    victim = _fixture()
    before = victim.entries()
    refused = _refused(
        lambda: victim.import_manifest(json.dumps(batch)))
    return _scenario("surrogate_manifest_batch_atomic",
                     refused and victim.entries() == before
                     and victim.get("novo", "n1") is None,
                     refused=refused, entries_after=len(victim))


def _oversized_inputs() -> dict[str, Any]:
    index = _fixture()
    before = index.entries()
    checks = [
        lambda: index.register("web", "big", title="t",
                               body="x" * 200_001),
        lambda: index.register("web", "big", title="t" * 501,
                               body="b"),
        lambda: index.register("web", "big", title="t", body="b",
                               links=[f"l{i}" for i in range(201)]),
        lambda: index.import_manifest("x" * 12_001),
        lambda: index.search("peer", limit=0),
        lambda: index.search("peer", limit=101),
        lambda: index.search("peer", ranking="bogus"),
        lambda: index.search("peer", candidates="bogus"),
        lambda: index.search(123),  # type: ignore[arg-type]
    ]
    refused = sum(_refused(check) for check in checks)
    return _scenario("oversized_and_invalid_inputs_refused",
                     refused == len(checks)
                     and index.entries() == before,
                     refused=refused, checks=len(checks),
                     entries_after=len(index))


def _empty_inputs() -> dict[str, Any]:
    index = _fixture()
    index.register("web", "empty", title="", body="")
    empty_hits = index.search("") + index.search("   ") \
        + index.search("?!...")
    report = index.vocabulary_report("")
    return _scenario("empty_inputs",
                     empty_hits == []
                     and report["status"] == "empty_query"
                     and index.search("peer offline"),
                     empty_hits=len(empty_hits),
                     entries_after=len(index))


def _massive_oov() -> dict[str, Any]:
    index = _fixture()
    oov = " ".join(f"zxqw{i}vbnm" for i in range(1000))
    all_oov = index.search(oov)
    mixed = index.search(f"peer {oov}")
    report = index.vocabulary_report(oov)
    return _scenario("massive_oov_query",
                     all_oov == [] and bool(mixed)
                     and mixed[0]["id"] in ("a1", "a2")
                     and report["status"] == "all_oov"
                     and report["oov_count"] == 1000,
                     all_oov_hits=len(all_oov),
                     mixed_hits=len(mixed),
                     oov_count=report["oov_count"])


def _extreme_duplicates() -> dict[str, Any]:
    index = ContentIndex()
    for i in range(200):
        index.register("web", f"copy-{i:03d}", title="Mesmo titulo",
                       body="mesmo conteudo repetido")
    index.register("web", "distinct", title="Outro",
                   body="conteudo distinto repetido")
    default = index.search("repetido", limit=10)
    deduped = index.search("repetido", limit=10,
                           dedupe="temporal")
    suppressed = max((h.get("duplicates_suppressed", 0)
                      for h in deduped), default=0)
    capped = max((len(h.get("suppressed_ids", []))
                  for h in deduped), default=0)
    return _scenario("extreme_duplicates",
                     len(default) == 10 and len(deduped) == 2
                     and suppressed == 199 and capped == 20,
                     copies=200, default_hits=len(default),
                     deduped_hits=len(deduped),
                     duplicates_suppressed=suppressed,
                     suppressed_ids_capped=capped)


def _orphan_posting() -> dict[str, Any]:
    index = _fixture()
    baseline = index.search("peer offline")
    # Partial in-memory corruption: postings pointing at entries
    # that do not exist, one of them outscoring every live hit.
    index._postings["peer"][("web", "ghost")] = 999_999
    index._postings["fantasma"] = {("web", "ghost"): 999_999}
    after = index.search("peer offline")
    ghost_only = index.search("fantasma")
    relaxed = index.search("fantasma peer")
    report = index.vocabulary_report("fantasma")
    return _scenario("orphan_posting_partial_index",
                     after == baseline and ghost_only == []
                     and all(h["id"] != "ghost" for h in relaxed)
                     and report["status"] == "all_oov",
                     baseline_hits=len(baseline),
                     hits_after=len(after),
                     ghost_only_hits=len(ghost_only),
                     relaxed_hits=len(relaxed))


def _missing_posting() -> dict[str, Any]:
    index = _fixture()
    del index._postings["culinaria"]
    lost = index.search("culinaria")
    intact = index.search("peer offline")
    return _scenario("missing_posting_partial_loss",
                     lost == []
                     and [h["id"] for h in intact] == ["a1", "a2"],
                     lost_hits=len(lost), intact_hits=len(intact))


def _duplicate_register() -> dict[str, Any]:
    index = _fixture()
    before = index.entries()
    refused = _refused(lambda: index.register(
        "web", "a1", title="sobrescrito", body="sobrescrito"))
    return _scenario("duplicate_register_no_overwrite",
                     refused and index.entries() == before,
                     refused=refused, entries_after=len(index))


def _capacity_refusal() -> dict[str, Any]:
    index = ContentIndex(max_entries=2)
    index.register("web", "a1", title="um", body="um")
    index.register("web", "a2", title="dois", body="dois")
    refused = _refused(lambda: index.register(
        "web", "a3", title="tres", body="tres"))
    batch = {"version": 1, "entries": [
        {"source": "novo", "id": "n1", "title": "t",
         "body": "b", "links": []}]}
    import_refused = _refused(
        lambda: index.import_manifest(json.dumps(batch)))
    return _scenario("capacity_refusal_atomic",
                     refused and import_refused and len(index) == 2,
                     register_refused=refused,
                     import_refused=import_refused,
                     entries_after=len(index))


def _determinism_and_order() -> dict[str, Any]:
    forward = _fixture()
    backward = ContentIndex()
    for entry in reversed(forward.entries()):
        backward.register(entry["source"], entry["id"],
                          title=entry["title"], body=entry["body"],
                          links=entry["links"])
    same_order = forward.search("peer offline") \
        == backward.search("peer offline")
    repeats = {json.dumps(forward.search("peer offline"),
                           sort_keys=True) for _ in range(25)}
    return _scenario("determinism_and_ingestion_order",
                     same_order and len(repeats) == 1,
                     same_across_order=same_order,
                     distinct_repeat_results=len(repeats),
                     repeats=25)


def _cross_query_isolation() -> dict[str, Any]:
    index = _fixture()
    first = index.search("peer offline")
    index.search("culinaria receita")
    _refused(lambda: index.import_manifest("{quebrado"))
    _refused(lambda: index.register(
        "web", "bad", title="t", body=_SURROGATE))
    index.search("zxqw inexistente")
    again = index.search("peer offline")
    return _scenario("cross_query_isolation",
                     again == first and len(index) == 3,
                     hits=len(again), entries_after=len(index))


_SCENARIOS: tuple[Callable[[], dict[str, Any]], ...] = (
    _truncated_manifest,
    _corrupt_frame,
    _tampered_saved_index,
    _credential_manifest,
    _surrogate_register,
    _surrogate_replace,
    _surrogate_manifest_batch,
    _oversized_inputs,
    _empty_inputs,
    _massive_oov,
    _extreme_duplicates,
    _orphan_posting,
    _missing_posting,
    _duplicate_register,
    _capacity_refusal,
    _determinism_and_order,
    _cross_query_isolation,
)


def evaluate() -> dict[str, Any]:
    """Run every scenario; return the evidence manifest."""
    start = time.perf_counter()
    scenarios = []
    for run in _SCENARIOS:
        try:
            scenarios.append(run())
        except Exception as exc:  # a crash is a failed scenario
            scenarios.append(_scenario(
                run.__name__.lstrip("_"), False,
                crash=f"{type(exc).__name__}: {exc}"))
    canonical = json.dumps(scenarios, ensure_ascii=False,
                           sort_keys=True, separators=(",", ":"))
    passed = sum(1 for s in scenarios if s["passed"])
    return {
        "schema": 1,
        "kind": "aurix-fault-injection-evidence",
        "synthetic": True,
        "scenario_count": len(scenarios),
        "passed": passed,
        "failed": len(scenarios) - passed,
        "scenarios": scenarios,
        "results_sha256": hashlib.sha256(
            canonical.encode("utf-8")).hexdigest(),
        "duration_ms": round(
            (time.perf_counter() - start) * 1000, 3),
    }
