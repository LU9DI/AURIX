"""AZTI-20 shadow proof of the #171 stopword rescue, off synthetic.

Pre-registered in docs/STOPWORD_SHADOW_AZTI20.md BEFORE the corpus
was downloaded or measured: SQuAD v1.1 dev (CC BY-SA 4.0, public
licence only -- no real Lucas corpus, no invented consent), a
deterministic 20% hash sample of its natural questions, the other
~80% left untouched as reserve.  Shadow means the opt-in rescue is
computed next to the default baseline and nothing is served or
promoted; the default is verified identical before/after.

Gate (all required): rescue fires on >= 30 eligible queries,
shadow Recall@10 on baseline-failing queries > 0, one-sided paired
sign test p < 0.01, ZERO regressions on baseline-passing queries,
non-rescue queries identical to baseline, default unchanged.
Failing the gate is recorded as negative evidence; no tuning and
no re-run on this sample.  CI tests are offline (synthetic
SQuAD-shaped fixture); only the research runner downloads data.
"""

from __future__ import annotations

import hashlib
import math
import re
import time
import unicodedata
from typing import Any

from aurix.content_index import ContentIndex
from aurix.stopword_search import search_stopwords

SQUAD_DEV = {
    "dataset": "squad-v1.1-dev",
    "source": "SQuAD v1.1 dev (Rajpurkar et al. 2016)",
    "source_url": ("https://rajpurkar.github.io/SQuAD-explorer"
                   "/dataset/dev-v1.1.json"),
    "license": "CC-BY-SA-4.0",
    "consent_basis": "public-license",
    "documents": 2067,
    "questions": 10570,
}
SAMPLE_SALT = "aurix-azti20-stopword-shadow-v1"
MAX_TERMS = 20
_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)


def _unique_terms(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text)
                     if not unicodedata.combining(c))
    return list(dict.fromkeys(_TOKEN_RE.findall(folded.lower())))


def in_sample(query_id: str) -> bool:
    """AZTI-20: deterministic 20% hash sample, results-blind."""
    digest = hashlib.sha256(
        f"{SAMPLE_SALT}:{query_id}".encode()).hexdigest()
    return int(digest[:8], 16) % 5 == 0


def parse_squad(data: Any) -> tuple[list[dict], list[dict]]:
    """SQuAD JSON -> (paragraph documents, questions with gold id).

    Fail-closed: malformed shapes, empty text and duplicate
    question ids raise instead of being silently repaired.
    """
    if not isinstance(data, dict) or not isinstance(
            data.get("data"), list) or not data["data"]:
        raise ValueError("squad data must hold a non-empty 'data' list")
    documents: list[dict] = []
    questions: list[dict] = []
    seen_qids: set[str] = set()
    for article in data["data"]:
        title = article.get("title") if isinstance(article, dict) \
            else None
        paragraphs = article.get("paragraphs") \
            if isinstance(article, dict) else None
        if not isinstance(title, str) or not title.strip() \
                or not isinstance(paragraphs, list) or not paragraphs:
            raise ValueError("article needs title and paragraphs")
        for paragraph in paragraphs:
            context = paragraph.get("context") \
                if isinstance(paragraph, dict) else None
            qas = paragraph.get("qas") \
                if isinstance(paragraph, dict) else None
            if not isinstance(context, str) or not context.strip() \
                    or not isinstance(qas, list):
                raise ValueError("paragraph needs context and qas")
            doc_id = f"p{len(documents)}"
            documents.append({"id": doc_id, "title": title[:500],
                              "body": context})
            for qa in qas:
                qid = qa.get("id") if isinstance(qa, dict) else None
                question = qa.get("question") \
                    if isinstance(qa, dict) else None
                if not isinstance(qid, str) or not qid \
                        or not isinstance(question, str) \
                        or not question.strip():
                    raise ValueError("qa needs id and question")
                if qid in seen_qids:
                    raise ValueError(f"duplicate question id {qid}")
                seen_qids.add(qid)
                questions.append({"id": qid, "query": question,
                                  "gold": doc_id})
    if not questions:
        raise ValueError("no questions parsed")
    return documents, questions


def evaluate_shadow(data: Any, *, limit: int = 10) -> dict[str, Any]:
    """Run the frozen AZTI-20 protocol on parsed SQuAD-shaped data."""
    documents, questions = parse_squad(data)
    index = ContentIndex(max_entries=max(10000, len(documents)))
    for doc in documents:
        index.register("squad-dev", doc["id"], title=doc["title"],
                       body=doc["body"])
    sampled = [q for q in questions if in_sample(q["id"])]
    eligible = [q for q in sampled
                if len(_unique_terms(q["query"])) <= MAX_TERMS]
    fired = failing = passing = 0
    failing_shadow_hits = passing_shadow_hits = 0
    passing_regressions = only_shadow = only_baseline = 0
    nonrescue_total = nonrescue_identical = 0
    default_unchanged = 0
    base_hits = shadow_hits = 0
    latencies_ms: list[float] = []
    for item in eligible:
        query, gold = item["query"], item["gold"]
        baseline = [h["id"] for h in index.search(query, limit=limit)]
        start = time.perf_counter()
        shadow = search_stopwords(index, query, limit=limit)
        latencies_ms.append((time.perf_counter() - start) * 1000)
        shadow_ids = [h["id"] for h in shadow]
        rescue = bool(shadow and shadow[0]["stopword_rescue"])
        default_unchanged += [h["id"] for h in index.search(
            query, limit=limit)] == baseline
        base_hit, shadow_hit = gold in baseline, gold in shadow_ids
        base_hits += base_hit
        shadow_hits += shadow_hit
        only_shadow += shadow_hit and not base_hit
        only_baseline += base_hit and not shadow_hit
        if rescue:
            fired += 1
        else:
            nonrescue_total += 1
            nonrescue_identical += shadow_ids == baseline
        if base_hit:
            passing += 1
            passing_shadow_hits += shadow_hit
            passing_regressions += not shadow_hit
        else:
            failing += 1
            failing_shadow_hits += shadow_hit
    n = len(eligible)
    discordant = only_shadow + only_baseline
    p_value = (sum(math.comb(discordant, k)
                   for k in range(only_shadow, discordant + 1))
               / 2 ** discordant) if discordant else 1.0
    latencies_ms.sort()
    p95 = latencies_ms[min(len(latencies_ms) - 1,
                           math.ceil(0.95 * len(latencies_ms)) - 1)] \
        if latencies_ms else 0.0
    result = {
        "protocol": "AZTI-20 shadow (20% hash sample, reserve untouched)",
        "documents": len(documents),
        "questions_total": len(questions),
        "sampled": len(sampled),
        "ineligible_over_20_terms": len(sampled) - n,
        "eligible": n,
        "rescue_fired": fired,
        "failing_queries": failing,
        "failing_baseline_recall_at_10": 0.0,
        "failing_shadow_recall_at_10":
            failing_shadow_hits / failing if failing else 0.0,
        "passing_queries": passing,
        "passing_shadow_recall_at_10":
            passing_shadow_hits / passing if passing else 0.0,
        "passing_regressions": passing_regressions,
        "overall_baseline_recall_at_10": base_hits / n if n else 0.0,
        "overall_shadow_recall_at_10": shadow_hits / n if n else 0.0,
        "only_shadow": only_shadow,
        "only_baseline": only_baseline,
        "sign_test_p_one_sided": p_value,
        "nonrescue_identical": nonrescue_identical,
        "nonrescue_total": nonrescue_total,
        "default_unchanged": default_unchanged,
        "shadow_p95_ms": p95,
    }
    result["gate"] = {
        "fired_at_least_30": fired >= 30,
        "failing_recall_above_zero":
            result["failing_shadow_recall_at_10"] > 0,
        "sign_test_p_below_0_01": p_value < 0.01,
        "zero_passing_regressions": passing_regressions == 0,
        "nonrescue_identical_all":
            nonrescue_identical == nonrescue_total,
        "default_unchanged_all": default_unchanged == n,
    }
    result["gate_met"] = all(result["gate"].values())
    result["promotion"] = ("none: shadow only, default unchanged; "
                           "promotion needs a real consenting "
                           "corpus and Lucas's decision")
    return result
