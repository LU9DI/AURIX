"""BEIR adapter: public licensed corpus -> frozen holdout evaluation.

This is the measurable milestone named in
docs/RANKING_IDF_DECISION.md: instead of more synthetic hardening,
measure ``current`` vs ``idf`` vs ``bm25`` on a real public corpus
with independent qrels, through the existing fail-closed manifest
loader and the pre-registered promotion gate. Nothing here promotes
a ranking or changes the default; ``gate_met`` is evidence for the
maintainer's explicit decision only.

Chosen dataset: BEIR NFCorpus (see docs/BEIR_NFCORPUS_HOLDOUT.md
for the licence record, the rejected alternatives, and the measured
numbers). The dataset itself is never vendored into this repository:
the maintainer downloads the official archive, this adapter verifies
its published MD5, converts it to an ``aurix-real-corpus`` manifest,
and the existing loader re-validates provenance, checksum and
privacy patterns before anything is measured.

Protocol, fixed before looking at per-query results:

- Frozen holdout: 200 of the 323 NFCorpus test queries, selected by
  ``sha256("aurix-nfcorpus-holdout-v1:<query-id>")`` order. The
  selection depends only on query ids, never on results, and the
  remaining 123 test queries stay untouched for a future check.
  That check is ``selection="reserved"`` / ``--reserved``: the exact
  complement, measured once with the variant frozen on the holdout
  (bm25, ``candidates="relaxed"``), no tuning and no re-test.
- Behavioural dedup: queries whose sorted unique token set is
  identical behave identically under AND candidate generation and
  every ranking, so duplicates are dropped (first id kept) and
  counted, never silently merged. Documents with an identical token
  multiset are counted as behavioural duplicates but kept, because
  qrels point at them; removing them would rewrite the judgments.
- Pooling: the union of the top-10 of ``current``/``idf``/``bm25``
  per holdout query, reported with judged-positive coverage and
  pool recall. Unjudged pool documents are *not* treated as
  irrelevant and no judgment is invented; pooling only measures how
  much of what the rankers surface the qrels actually cover.
- Behaviour families: holdout queries grouped procedurally by
  candidate-set size under ``current`` (empty / 1-9 / 10-99 / 100+)
  crossed with query token count (1-2 / 3-4 / 5+), so a delta
  concentrated in one family cannot pose as a general gain.
"""

from __future__ import annotations

import collections
import hashlib
import json
import math
import pathlib
import re
import statistics
import unicodedata
import zipfile
from typing import Any

from aurix.content_index import ContentIndex
from aurix.evaluation.corpus_loader import corpus_digest, promotion_gate
from aurix.evaluation.ranking import (
    _metrics, evaluate, relevance_threshold)
from aurix.evaluation.retrieval_quality import paired_harness

HOLDOUT_SALT = "aurix-nfcorpus-holdout-v1"
HOLDOUT_SIZE = 200
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_MAX_MEMBER = 64_000_000

# Recorded 2026-12-16 from the official BEIR archive. The MD5 is the
# one BEIR publishes for nfcorpus.zip; the SHA-256 is of the archive
# as downloaded that day. Licence: the BEIR/Hugging Face dataset
# card declares CC BY-SA 4.0 and the underlying NutritionFacts.org
# material is CC BY-SA 4.0; the BEIR paper itself lists NFCorpus as
# "licence not reported", so the data is used for local measurement
# only and is not redistributed from this repository.
NFCORPUS = {
    "dataset": "nfcorpus",
    "source": "BEIR NFCorpus (Boteva et al. 2016, via BEIR)",
    "source_url": ("https://public.ukp.informatik.tu-darmstadt.de"
                   "/thakur/BEIR/datasets/nfcorpus.zip"),
    "license": "CC-BY-SA-4.0",
    "published_md5": "a89dba18a62ef92f7d323ec890a0d38d",
    "archive_sha256": ("efe5be03f8c5b86a5870102d0599d227c8c6e2484"
                       "328e68c6522560385671b0b"),
    "archive_bytes": 2_448_432,
    "documents": 3633,
    "test_queries": 323,
}

# Cross-domain one-shot holdouts pre-registered 2026-12-16 in
# docs/BEIR_FIQA_ARGUANA_HOLDOUT.md (NFCorpus is spent and must not
# be reused). MD5s are the values BEIR publishes for the official
# archives; licence record: BEIR/Hugging Face cards declare
# CC BY-SA 4.0 for both, the BEIR paper lists FiQA-2018 as
# "licence not reported" by its original authors and ArguAna
# upstream as CC BY 4.0 -- local measurement only, consent_basis
# public-license, data never redistributed from this repository.
FIQA = {
    "dataset": "fiqa",
    "source": "BEIR FiQA-2018 (Maia et al. 2018, via BEIR)",
    "source_url": ("https://public.ukp.informatik.tu-darmstadt.de"
                   "/thakur/BEIR/datasets/fiqa.zip"),
    "license": "CC-BY-SA-4.0 (card); original licence not reported",
    "published_md5": "17918ed23cd04fb15047f73e6c3bd9d9",
    "documents": 57638,
    "test_queries": 648,
}

ARGUANA = {
    "dataset": "arguana",
    "source": "BEIR ArguAna (Wachsmuth et al. 2018, via BEIR)",
    "source_url": ("https://public.ukp.informatik.tu-darmstadt.de"
                   "/thakur/BEIR/datasets/arguana.zip"),
    "license": "CC-BY-SA-4.0 (card); upstream CC-BY-4.0",
    "published_md5": "8ad3e3c2a5867cdced806d6503f29b99",
    "documents": 8674,
    "test_queries": 1406,
}

BEIR_SPECS = {"nfcorpus": NFCORPUS, "fiqa": FIQA, "arguana": ARGUANA}


def _tokens(text: str) -> list[str]:
    """Same accent/case folding as aurix.content_index._tokens."""
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return _TOKEN_RE.findall(folded.lower())


def frozen_holdout(query_ids: Any, *, size: int = HOLDOUT_SIZE,
                   salt: str = HOLDOUT_SALT) -> list[str]:
    """Deterministic holdout: hash order of ids, results-blind."""
    ids = sorted({str(q) for q in query_ids})
    if type(size) is not int or not 1 <= size <= len(ids):
        raise ValueError("holdout size must be within the query set")
    ranked = sorted(
        ids,
        key=lambda q: hashlib.sha256(
            f"{salt}:{q}".encode()).hexdigest())
    return sorted(ranked[:size])


def reserved_complement(query_ids: Any, *,
                        holdout_size: int = HOLDOUT_SIZE,
                        salt: str = HOLDOUT_SALT) -> list[str]:
    """The queries the frozen holdout did not take, sorted.

    For NFCorpus test this is the 323-200=123 reserved set: the
    exact complement of ``frozen_holdout``, selected by the same
    id-only hash order, so it was fixed before any result existed.
    """
    ids = sorted({str(q) for q in query_ids})
    if type(holdout_size) is not int \
            or not 1 <= holdout_size < len(ids):
        raise ValueError(
            "holdout size must leave a non-empty reserved set")
    holdout = set(frozen_holdout(ids, size=holdout_size, salt=salt))
    return [q for q in ids if q not in holdout]


def holdout_digest(query_ids: Any) -> str:
    """SHA-256 of the sorted holdout ids, one per line."""
    return hashlib.sha256(
        "\n".join(sorted(query_ids)).encode()).hexdigest()


def behaviour_signature(text: str) -> tuple[str, ...]:
    """Sorted unique tokens: identical signature, identical search."""
    return tuple(sorted(set(_tokens(text))))


def dedup_queries(queries: list[dict]) -> tuple[list[dict], list[str]]:
    """Drop behavioural duplicate queries, keeping the first id.

    ``queries`` items carry ``id``/``query``/``qrels``. Returns
    ``(kept, removed_ids)``; qrels of removed queries are discarded
    with them, never merged into the representative, because merged
    judgments would be judgments nobody made.
    """
    seen: dict[tuple[str, ...], str] = {}
    kept: list[dict] = []
    removed: list[str] = []
    for item in sorted(queries, key=lambda q: q["id"]):
        signature = behaviour_signature(item["query"])
        if signature in seen:
            removed.append(item["id"])
        else:
            seen[signature] = item["id"]
            kept.append(item)
    return kept, removed


def document_behaviour_duplicates(entries: list[dict]) -> dict:
    """Count documents sharing an identical token multiset.

    Counted, not removed: qrels reference these ids, and deleting a
    judged document would silently change the relevance data.
    """
    signatures = collections.Counter(
        tuple(sorted(collections.Counter(
            _tokens(f"{e['title']} {e['body']}")).items()))
        for e in entries)
    return {
        "documents": len(entries),
        "unique_behaviour_signatures": len(signatures),
        "duplicate_documents": sum(
            count - 1 for count in signatures.values()),
    }


def behaviour_family(candidate_count: int, token_count: int) -> str:
    """Procedural family: candidate-set size x query length."""
    if candidate_count == 0:
        size = "empty"
    elif candidate_count < 10:
        size = "1-9"
    elif candidate_count < 100:
        size = "10-99"
    else:
        size = "100+"
    length = ("1-2tok" if token_count <= 2
              else "3-4tok" if token_count <= 4 else "5+tok")
    return f"{size}/{length}"


def _ndcg10(ranked_ids: list[str], qrels: dict[str, int]) -> float:
    """nDCG@10 with grade gains, mirroring ranking._metrics."""
    dcg = sum(qrels.get(i, 0) / math.log2(k + 2)
              for k, i in enumerate(ranked_ids[:10]))
    ideal = sorted(qrels.values(), reverse=True)[:10]
    idcg = sum(g / math.log2(k + 2) for k, g in enumerate(ideal))
    return dcg / idcg if idcg else 0.0


def pooling_report(index: Any, queries: list[dict], *,
                   depth: int = 10) -> dict:
    """Top-``depth`` pool of the three rankings, judgment coverage.

    Reports how much of the pooled output carries a positive qrel
    and how much of the judged relevant set the pool reaches. It
    invents no judgments: unjudged means unjudged.
    """
    if type(depth) is not int or not 1 <= depth <= 100:
        raise ValueError("pooling depth must be an int in 1..100")
    pool_sizes: list[int] = []
    judged_share: list[float] = []
    recall_grade1: list[float] = []
    recall_grade2: list[float] = []
    unique: collections.Counter = collections.Counter()
    for item in queries:
        tops = {ranking: [hit["id"] for hit in index.search(
            item["query"], limit=depth, ranking=ranking,
            candidates="and")]
            for ranking in ("current", "idf", "bm25")}
        pool = set().union(*(set(v) for v in tops.values()))
        pool_sizes.append(len(pool))
        qrels = item["qrels"]
        judged_share.append(
            sum(1 for d in pool if qrels.get(d, 0) >= 1) / len(pool)
            if pool else 0.0)
        for grade, sink in ((1, recall_grade1), (2, recall_grade2)):
            relevant = {d for d, g in qrels.items() if g >= grade}
            sink.append(len(pool & relevant) / len(relevant)
                        if relevant else 0.0)
        for ranking, ids in tops.items():
            others = set().union(*(
                set(v) for k, v in tops.items() if k != ranking))
            unique[ranking] += len(set(ids) - others)
    return {
        "depth": depth,
        "queries": len(queries),
        "empty_pools": sum(1 for s in pool_sizes if s == 0),
        "mean_pool_size": round(statistics.mean(pool_sizes), 4),
        "mean_judged_positive_share": round(
            statistics.mean(judged_share), 4),
        "mean_pool_recall_grade1": round(
            statistics.mean(recall_grade1), 4),
        "mean_pool_recall_grade2": round(
            statistics.mean(recall_grade2), 4),
        "unique_contributions": {
            ranking: unique[ranking]
            for ranking in ("current", "idf", "bm25")},
    }


def family_report(index: Any, queries: list[dict]) -> dict:
    """Per-family query counts and bm25-vs-current nDCG@10 delta."""
    families: dict[str, list[float]] = collections.defaultdict(list)
    for item in queries:
        current_ids = [hit["id"] for hit in index.search(
            item["query"], limit=100, ranking="current",
            candidates="and")]
        bm25_ids = [hit["id"] for hit in index.search(
            item["query"], limit=100, ranking="bm25",
            candidates="and")]
        family = behaviour_family(
            len(current_ids), len(behaviour_signature(item["query"])))
        families[family].append(
            _ndcg10(bm25_ids, item["qrels"])
            - _ndcg10(current_ids, item["qrels"]))
    return {
        family: {
            "queries": len(deltas),
            "bm25_minus_current_ndcg10": round(
                statistics.mean(deltas), 4),
        }
        for family, deltas in sorted(families.items())
    }


def _read_member(archive: zipfile.ZipFile, name: str) -> str:
    info = archive.getinfo(name)
    if info.file_size > _MAX_MEMBER:
        raise ValueError(f"BEIR member too large: {name}")
    return archive.read(name).decode("utf-8")


def beir_zip_to_manifest(zip_path: Any, *, retrieved: str,
                         spec: dict = NFCORPUS,
                         split: str = "test",
                         holdout_size: int = HOLDOUT_SIZE,
                         selection: str = "holdout",
                         ) -> tuple[dict, dict]:
    """Convert an official BEIR archive to a corpus manifest.

    Verifies the published MD5 before parsing anything, selects the
    frozen holdout from the split's judged queries, drops
    behavioural duplicate queries, and returns ``(manifest, report)``.
    ``selection="reserved"`` instead selects the exact complement
    of the frozen holdout (NFCorpus test: 323-200=123 queries) for
    the single pre-registered confirmation run; there behavioural
    duplicates are counted in the report but *kept*, because the
    registered denominator is the full reserved set, all-OOV
    queries included.
    The manifest is the exact shape ``corpus_loader`` validates;
    query ids live only in the report, because the manifest format
    keys queries by text. Any inconsistency (missing judged
    document, grade outside 0..2, duplicate corpus id) refuses the
    whole conversion instead of repairing evidence.
    """
    if selection not in ("holdout", "reserved"):
        raise ValueError("selection must be 'holdout' or 'reserved'")
    raw = pathlib.Path(zip_path).read_bytes()
    if hashlib.md5(raw).hexdigest() != spec["published_md5"]:
        raise ValueError(
            "BEIR archive MD5 does not match the published value; "
            "nothing converted")
    dataset = spec["dataset"]
    with zipfile.ZipFile(pathlib.Path(zip_path)) as archive:
        corpus_lines = _read_member(
            archive, f"{dataset}/corpus.jsonl").splitlines()
        query_lines = _read_member(
            archive, f"{dataset}/queries.jsonl").splitlines()
        qrel_lines = _read_member(
            archive, f"{dataset}/qrels/{split}.tsv").splitlines()
    entries: list[dict] = []
    seen_ids: set[str] = set()
    for line in corpus_lines:
        if not line.strip():
            continue
        doc = json.loads(line)
        doc_id = str(doc["_id"])
        if doc_id in seen_ids:
            raise ValueError("duplicate corpus id; nothing converted")
        seen_ids.add(doc_id)
        title = doc.get("title") or ""
        if len(title) > 500:
            raise ValueError("corpus title over index limit; refused")
        entries.append({
            "source": f"beir-{dataset}", "id": doc_id,
            "title": title, "body": doc["text"], "links": []})
    query_text = {}
    for line in query_lines:
        if line.strip():
            item = json.loads(line)
            query_text[str(item["_id"])] = item["text"]
    qrels: dict[str, dict[str, int]] = collections.defaultdict(dict)
    for line in qrel_lines[1:]:
        if not line.strip():
            continue
        query_id, doc_id, score = line.split("\t")
        grade = int(score)
        if grade not in (0, 1, 2):
            raise ValueError(
                "qrel grade outside 0..2; loader would refuse it")
        if doc_id not in seen_ids:
            raise ValueError(
                "qrel points at a document outside the corpus")
        if query_id not in query_text:
            raise ValueError("qrel points at an unknown query")
        qrels[query_id][doc_id] = grade
    holdout_ids = frozen_holdout(qrels.keys(), size=holdout_size)
    if selection == "reserved":
        selected_ids = reserved_complement(
            qrels.keys(), holdout_size=holdout_size)
    else:
        selected_ids = holdout_ids
    selected = [{"id": qid, "query": query_text[qid],
                 "qrels": dict(sorted(qrels[qid].items()))}
                for qid in selected_ids]
    if selection == "reserved":
        # Registered denominator is the whole reserved set:
        # duplicates are reported, never removed.
        _deduped, duplicate_ids = dedup_queries(selected)
        kept, removed = selected, []
    else:
        kept, removed = dedup_queries(selected)
        duplicate_ids = removed
    manifest_queries = [{"query": item["query"],
                         "qrels": item["qrels"]} for item in kept]
    manifest = {
        "version": 1, "kind": "aurix-real-corpus",
        "provenance": {
            "source": spec["source"],
            "source_url": spec["source_url"],
            "license": spec["license"],
            "retrieved": retrieved,
            "held_out": True,
            "qrels_independent": True,
            "consent_basis": "public-license",
        },
        "sha256": corpus_digest(entries, manifest_queries),
        "entries": entries,
        "queries": manifest_queries,
    }
    report = {
        "dataset": dataset, "split": split,
        "archive_md5": spec["published_md5"],
        "archive_sha256": hashlib.sha256(raw).hexdigest(),
        "documents": len(entries),
        "split_queries": len(qrels),
        "holdout_size": len(holdout_ids),
        "holdout_digest": holdout_digest(holdout_ids),
        "holdout_query_ids": holdout_ids,
        "selection": selection,
        "selected_size": len(selected_ids),
        "selected_digest": holdout_digest(selected_ids),
        "selected_query_ids": selected_ids,
        "behavioural_duplicate_query_ids": duplicate_ids,
        "dedup_removed_query_ids": removed,
        "queries_measured": len(kept),
        "document_behaviour": document_behaviour_duplicates(entries),
    }
    return manifest, report


def load_beir_zip(zip_path: Any, *, spec: dict,
                  split: str = "test") -> tuple[Any, list[dict], dict]:
    """Verified BEIR archive -> (index, all judged queries, report).

    For collections the manifest loader cannot carry (FiQA has
    57,638 documents, over the default index bound and the 32 MB
    manifest cap; ArguAna queries are full arguments, over the
    500-char manifest query cap). The archive MD5 is verified
    against the published value before anything is parsed, member
    sizes are capped, duplicate corpus ids refuse the whole load,
    and every document still passes ``ContentIndex.register``
    validation (id shape, title/body bounds) into an index whose
    capacity is explicitly opted in for this corpus size. No
    subsampling: the full corpus is indexed, so numbers stay
    comparable to the BEIR task instead of an inflated subset.

    Selection is every judged query of the split, sorted by id,
    behavioural duplicates counted and kept (the registered
    denominator is the full judged set). Qrels pointing at a
    document absent from the corpus (ArguAna ships 5) are kept
    and counted: the judged document is simply unretrievable and
    stays in the ideal ranking, exactly as BEIR evaluates it --
    dropping the query or the judgment would rewrite the task.
    Grades outside 0..2 and qrels for unknown queries refuse.
    """
    raw = pathlib.Path(zip_path).read_bytes()
    if hashlib.md5(raw).hexdigest() != spec["published_md5"]:
        raise ValueError(
            "BEIR archive MD5 does not match the published value; "
            "nothing loaded")
    dataset = spec["dataset"]
    with zipfile.ZipFile(pathlib.Path(zip_path)) as archive:
        corpus_lines = _read_member(
            archive, f"{dataset}/corpus.jsonl").splitlines()
        query_lines = _read_member(
            archive, f"{dataset}/queries.jsonl").splitlines()
        qrel_lines = _read_member(
            archive, f"{dataset}/qrels/{split}.tsv").splitlines()
    docs: list[tuple[str, str, str]] = []
    seen_ids: set[str] = set()
    for line in corpus_lines:
        if not line.strip():
            continue
        doc = json.loads(line)
        doc_id = str(doc["_id"])
        if doc_id in seen_ids:
            raise ValueError("duplicate corpus id; nothing loaded")
        seen_ids.add(doc_id)
        docs.append((doc_id, doc.get("title") or "", doc["text"]))
    query_text = {}
    for line in query_lines:
        if line.strip():
            item = json.loads(line)
            query_text[str(item["_id"])] = item["text"]
    qrels: dict[str, dict[str, int]] = collections.defaultdict(dict)
    absent_qrel_docs = 0
    for line in qrel_lines[1:]:
        if not line.strip():
            continue
        query_id, doc_id, score = line.split("\t")
        grade = int(score)
        if grade not in (0, 1, 2):
            raise ValueError("qrel grade outside 0..2; refused")
        if query_id not in query_text:
            raise ValueError("qrel points at an unknown query")
        if doc_id not in seen_ids:
            absent_qrel_docs += 1
        qrels[query_id][doc_id] = grade
    index = ContentIndex(max_entries=max(10000, len(docs)))
    for doc_id, title, body in docs:
        index.register(f"beir-{dataset}", doc_id,
                       title=title, body=body)
    selected_ids = sorted(qrels)
    queries = [{"id": qid, "query": query_text[qid],
                "qrels": dict(sorted(qrels[qid].items()))}
               for qid in selected_ids]
    _deduped, duplicate_ids = dedup_queries(queries)
    report = {
        "dataset": dataset, "split": split,
        "archive_md5": spec["published_md5"],
        "archive_sha256": hashlib.sha256(raw).hexdigest(),
        "archive_bytes": len(raw),
        "documents": len(docs),
        "queries_measured": len(queries),
        "selected_digest": holdout_digest(selected_ids),
        "behavioural_duplicate_query_ids": duplicate_ids,
        "absent_qrel_documents": absent_qrel_docs,
        "self_document_queries": sum(
            1 for qid in selected_ids if qid in seen_ids),
        "index_capacity": index.max_entries,
    }
    return index, queries, report


def empty_cause(index: Any, query: str) -> str:
    """Why AND returns nothing (or ``nonempty``), via public search.

    Strata for the relaxed-candidates measurement: a query whose
    terms all exist but never co-occur is a different failure
    from one carrying out-of-vocabulary terms, and one with no
    known term at all cannot be rescued by any relaxation.
    """
    # Explicit AND everywhere: this classifies why the AND
    # baseline is empty; the active relaxed default would mask
    # exactly the rescuable strata being measured.
    if index.search(query, limit=1, candidates="and"):
        return "nonempty"
    terms = sorted(set(_tokens(query)))
    present = [t for t in terms
               if index.search(t, limit=1, candidates="and")]
    if not present:
        return "empty_all_oov"
    if len(present) < len(terms):
        return "empty_some_oov"
    return "empty_no_cooccurrence"


def relaxed_report(index: Any, queries: list[dict], *,
                   exclude_self: bool = False) -> dict:
    """Relaxed candidates vs AND, paired, explicit arms only.

    Candidate generation, not ranking: ``bm25`` + ``relaxed``
    against ``bm25`` + AND (isolates the fallback) and against
    ``current`` + AND (the historical default), plus the active
    baseline arm ``current`` + ``relaxed`` (promoted by Lucas
    2026-12-16; ranking ``current`` unchanged, bm25 still
    opt-in). Every arm passes ``candidates`` explicitly, so the
    active default cannot contaminate a baseline. Each arm
    reports P@10 (grade>=1, denominator 10) alongside nDCG@10:
    P@10 was not reported in the spent NFCorpus one-shot runs
    and those sets must not be re-run to fill it in -- the
    metric exists here for the next untouched corpus.
    Per-query nDCG@10 deltas go through the paired harness
    (bootstrap CI95, Holm across empty-cause strata, negative
    controls). Wins/losses against AND are structurally
    one-sided -- non-empty queries are returned unchanged and
    empty ones scored 0 -- so the delta and its CI are the
    evidence, not the win count.
    """
    import time

    # Binary qrels (FiQA/ArguAna) have no grade 2: MRR/top1 use
    # grade>=1 there, grade>=2 on graded sets, derived from the
    # qrels alone (ranking.relevance_threshold), never from output.
    threshold = relevance_threshold(queries)

    def run(ranking: str, candidates: str):
        per_query, rr, p10, top1, top1_rel, zeros, latencies = \
            [], [], [], 0, 0, 0, []
        empty_flags: list[bool] = []
        for item in queries:
            start = time.perf_counter()
            ids = [hit["id"] for hit in index.search(
                item["query"], limit=100, ranking=ranking,
                candidates=candidates)]
            if exclude_self:
                # BEIR rule: a query that is itself in the corpus
                # (ArguAna arguments, some FiQA ids) must not
                # retrieve itself, in any arm, before metrics.
                ids = [i for i in ids if i != item.get("id")]
            latencies.append((time.perf_counter() - start) * 1000)
            empty_flags.append(not ids)
            row = _metrics(ids, item["qrels"], threshold)
            per_query.append(row["ndcg10"])
            rr.append(row["rr"])
            p10.append(row["precision10"])
            top1 += row["top1_grade2"]
            top1_rel += row["top1_relevant"]
            zeros += not ids
        latencies.sort()
        return {
            "ndcg10": round(statistics.mean(per_query), 4),
            "precision10": round(statistics.mean(p10), 4),
            "mrr": round(statistics.mean(rr), 4),
            "mrr_grade2": round(statistics.mean(rr), 4)
            if threshold == 2 else None,
            "top1_grade2": top1 if threshold == 2 else None,
            "top1_relevant": top1_rel,
            "zero_queries": zeros,
            "zero_share": round(zeros / len(queries), 4),
            "latency_median_ms": round(
                statistics.median(latencies), 4),
            "latency_p95_ms": round(
                latencies[min(len(latencies) - 1,
                              math.ceil(0.95 * len(latencies)) - 1)], 4),
            "_per_query": per_query,
            "_empty": empty_flags,
        }

    relaxed = run("bm25", "relaxed")
    active = run("current", "relaxed")
    bm25_and = run("bm25", "and")
    current_and = run("current", "and")
    # Empty-cause strata from the post-exclusion AND result plus
    # vocabulary presence -- equivalent to empty_cause() without
    # a search per query term (ArguAna queries carry ~100 terms).
    causes = []
    for item, and_empty in zip(queries, current_and["_empty"]):
        if not and_empty:
            causes.append("nonempty")
            continue
        vocab = index.vocabulary_report(item["query"])
        if vocab["status"] == "all_oov" or not vocab["term_count"]:
            causes.append("empty_all_oov")
        elif vocab["oov_count"]:
            causes.append("empty_some_oov")
        else:
            causes.append("empty_no_cooccurrence")
    report = {
        "candidate": "bm25+relaxed (measured variant)",
        "active_baseline": "current+relaxed (promoted 2026-12-16)",
        "causes": dict(sorted(collections.Counter(causes).items())),
        "relevance_threshold": threshold,
        "exclude_self": exclude_self,
        "relaxed": {k: v for k, v in relaxed.items()
                    if not k.startswith("_")},
        "active": {k: v for k, v in active.items()
                   if not k.startswith("_")},
        "bm25_and": {k: v for k, v in bm25_and.items()
                     if not k.startswith("_")},
        "current_and": {k: v for k, v in current_and.items()
                        if not k.startswith("_")},
        "promotion_decision": "maintainer (not automatic)",
    }
    for name, baseline in (("vs_bm25_and", bm25_and),
                           ("vs_current_and", current_and)):
        harness = paired_harness(
            relaxed["_per_query"], baseline["_per_query"],
            strata=causes, resamples=10000)
        report[name] = {
            "overall": harness["overall"],
            "strata": harness["strata"],
            "negative_controls": harness["negative_controls"],
        }
    return report


def evaluate_holdout(index: Any, queries: list[dict]) -> dict:
    """Gate metrics + pooling + families on the frozen holdout.

    ``queries`` items carry ``id``/``query``/``qrels`` (the report
    side of the conversion); the index comes from the fail-closed
    loader. Promotes nothing.
    """
    metrics = evaluate(index, queries)
    return {
        "documents": len(index),
        "queries": len(queries),
        "metrics": metrics,
        "bm25_promotion_gate": promotion_gate(
            metrics, documents=len(index), queries=len(queries),
            candidate="bm25"),
        "pooling": pooling_report(index, queries),
        "families": family_report(index, queries),
        "relaxed_candidates": relaxed_report(index, queries),
        "promotion_decision": "maintainer (not automatic)",
    }


def main(argv: list[str] | None = None) -> int:
    """Convert + load + measure: python -m aurix.evaluation.beir ZIP

    Prints the conversion report and holdout evaluation as JSON.
    With ``--reserved`` it instead measures the reserved complement
    (323-200=123) once, with the frozen bm25+relaxed variant
    against the current-AND and bm25-AND baselines; that set is
    not pristine for the AND baselines (the 323-query aggregate
    was reported in the holdout record) and relaxed had never
    been measured on it. Nothing is promoted either way.
    """
    import datetime
    import sys
    import tempfile

    from aurix.evaluation.corpus_loader import load_real_corpus

    args = sys.argv[1:] if argv is None else argv
    reserved = "--reserved" in args
    args = [a for a in args if a != "--reserved"]
    if len(args) != 1:
        print("usage: python -m aurix.evaluation.beir "
              "<nfcorpus.zip> [--reserved]", file=sys.stderr)
        return 2
    manifest, report = beir_zip_to_manifest(
        args[0], retrieved=datetime.date.today().isoformat(),
        selection="reserved" if reserved else "holdout")
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / "nfcorpus-manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        index, _queries, _provenance = load_real_corpus(path)
    kept_ids = [qid for qid in report["selected_query_ids"]
                if qid not in report["dedup_removed_query_ids"]]
    queries = [{"id": qid, "query": item["query"],
                "qrels": item["qrels"]}
               for qid, item in zip(kept_ids, manifest["queries"])]
    if reserved:
        output = {"conversion": report,
                  "reserved_confirmation":
                      relaxed_report(index, queries)}
    else:
        output = {"conversion": report,
                  "evaluation": evaluate_holdout(index, queries)}
    print(json.dumps(output, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
