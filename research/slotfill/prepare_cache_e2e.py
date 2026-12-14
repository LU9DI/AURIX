"""Cache/passe unico na preparacao do corpus (custo), corpus50 real.

prepare_slotfill_corpus e o caminho plain do propose extraem mold
2x por linha (extract_molds + loop de frequencias) e
Mold.literal_tokens refaz regex a cada acesso (loops de geracao
acessam por mold/instancia). Evolucao: helper passe unico
molds+frequencias reusado nos dois caminhos + literal_tokens
cacheado no Mold congelado. Ordem/default identicos por construcao.

Gate fixado ANTES de implementar/rodar (2026-12-14): referencia =
algoritmo antigo reimplementado aqui (2 passes) sobre o corpus50
real; candidato = prepare_slotfill_corpus. 9 repeticoes
intercaladas. PASSOU iff campos do preparado identicos a
referencia (molds, frequencias, IDF, fragmentos, shapes,
fingerprint) E mediano prepare <=0.85*referencia E acesso repetido
a literal_tokens (20 passes pos-warm) <=0.5*recalculo regex.
Miss=FALHOU; opt-in/default intactos.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import statistics
import sys
import time
from collections import Counter
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "prepare-cache"
REPEATS = 9
THRESHOLDS = {"repeats": REPEATS, "corpus": "workspace limit=50 excl slotfill",
  "gate": "prepared fields == old-algorithm reference AND median "
          "prepare<=0.85*reference AND literal_tokens repeat<=0.5*regex",
  "fixed_before_running": "2026-12-14"}


def _corpus():
    from aurix.evaluation.slotfill import corpus_from_workspace
    root = pathlib.Path(__file__).resolve().parents[2]
    return corpus_from_workspace(root, limit=50, exclude=[
        "aurix/evaluation/slotfill.py",
        "aurix/evaluation/experimental_rerank.py"])


def _reference(sources):
    from aurix.evaluation.slotfill import (
        extract_fragments, extract_mold, extract_molds)
    molds = extract_molds(sources)
    frequencies = Counter()
    for source in sources:
        for line in source.splitlines():
            mold = extract_mold(line)
            if mold is not None:
                frequencies[mold] += 1
    document_frequency = Counter()
    for mold in molds:
        document_frequency.update(mold.literal_tokens)
    digest = hashlib.sha256()
    for source in sources:
        encoded = source.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
    return {
        "molds": tuple(molds),
        "frequencies": tuple(sorted(
            frequencies.items(), key=lambda i: "".join(i[0].parts))),
        "document_frequency": tuple(sorted(document_frequency.items())),
        "fragments": tuple(extract_fragments(molds, frequencies)),
        "single_mold_shapes": frozenset("".join(m.parts) for m in molds),
        "fingerprint": digest.hexdigest()}


def main():
    from aurix.evaluation.slotfill import prepare_slotfill_corpus
    corpus = _corpus()
    ref_times, new_times, prepared, reference = [], [], None, None
    for i in range(REPEATS):
        order = ("ref", "new") if i % 2 == 0 else ("new", "ref")
        for arm in order:
            t = time.perf_counter()
            if arm == "ref":
                reference = _reference(corpus)
                ref_times.append(time.perf_counter() - t)
            else:
                prepared = prepare_slotfill_corpus(corpus)
                new_times.append(time.perf_counter() - t)
    fields_equal = all(
        getattr(prepared, k) == reference[k] for k in reference)
    # literal_tokens: warm cache, then repeated access vs regex redo.
    for mold in prepared.molds:
        _ = mold.literal_tokens
    t = time.perf_counter()
    for _ in range(20):
        for mold in prepared.molds:
            _ = mold.literal_tokens
    cached_s = time.perf_counter() - t
    slot_parts = {"{name}", "{number}", "{string}"}
    t = time.perf_counter()
    for _ in range(20):
        for mold in prepared.molds:
            _ = frozenset(
                tok for part in mold.parts if part not in slot_parts
                for tok in re.findall(r"[A-Za-z_]\w*|[^\w\s]", part))
    regex_s = time.perf_counter() - t
    summary = {
        "molds": len(prepared.molds),
        "fragments": len(prepared.fragments),
        "reference_median_seconds": round(statistics.median(ref_times), 3),
        "prepare_median_seconds": round(statistics.median(new_times), 3),
        "prepare_ratio": round(
            statistics.median(new_times) / statistics.median(ref_times), 3),
        "literal_tokens_cached_seconds": round(cached_s, 3),
        "literal_tokens_regex_seconds": round(regex_s, 3),
        "literal_tokens_ratio": round(cached_s / regex_s, 3)}
    checks = {
        "fields_equal": fields_equal,
        "prepare_faster": summary["prepare_ratio"] <= 0.85,
        "literal_tokens_cached": summary["literal_tokens_ratio"] <= 0.5}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "verdict": verdict,
      "limit": "corpus50 local; igualdade de campos implica geracao "
               "identica (gate prepared anterior); wall sem Pool"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
