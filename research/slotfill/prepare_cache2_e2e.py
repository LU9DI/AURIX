"""Re-gate cache prepare: regex precompiladas + passe unico, corpus50.

Gate anterior (prepare_cache_e2e.py) FALHOU no ratio prepare
0,896>0,85 (campos identicos, literal_tokens 0,005): passe unico
sozinho economiza ~10% porque IDF/fragmentos refazem regex com
padrao string (re._compile por chamada) sobre 2859 molds.
Evolucao: padroes de literal_tokens e extract_fragments
precompilados no modulo. Referencia aqui e o algoritmo antigo
fiel (2 passes extract_mold + regex string), nao funcoes
compartilhadas ja otimizadas. Negativo anterior preservado.

Gate fixado ANTES de implementar/rodar (2026-12-14): corpus50
real, 9 repeticoes intercaladas referencia vs
prepare_slotfill_corpus. PASSOU iff campos identicos E mediano
prepare <=0.85*referencia. Miss=FALHOU; default intacto.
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
NAME = "prepare-cache2"
REPEATS = 9
THRESHOLDS = {"repeats": REPEATS, "corpus": "workspace limit=50 excl slotfill",
  "gate": "prepared fields == faithful old-algorithm reference AND "
          "median prepare<=0.85*reference",
  "fixed_before_running": "2026-12-14"}


def _corpus():
    from aurix.evaluation.slotfill import corpus_from_workspace
    root = pathlib.Path(__file__).resolve().parents[2]
    return corpus_from_workspace(root, limit=50, exclude=[
        "aurix/evaluation/slotfill.py",
        "aurix/evaluation/experimental_rerank.py"])


def _old_fragments(molds, frequencies):
    from aurix.evaluation.slotfill import Fragment
    counts = Counter()
    for mold in molds:
        shape = "".join(mold.parts)
        weight = frequencies[mold]
        for match in re.finditer(r"\.([A-Za-z_]\w*)\(", shape):
            depth = 0
            end = None
            for index in range(match.end() - 1, len(shape)):
                if shape[index] == "(":
                    depth += 1
                elif shape[index] == ")":
                    depth -= 1
                    if depth == 0:
                        end = index + 1
                        break
            if end is None:
                continue
            fragment = shape[match.start():end]
            if len(fragment) <= 48 and fragment.count("{") <= 2:
                counts[(fragment, "attribute_call", match.group(1))] += weight
        for match in re.finditer(
                r"\s(//|\*\*|[+\-*/%])\s(\{(?:name|number|string)\})", shape):
            fragment = f" {match.group(1)} {match.group(2)}"
            counts[(fragment, "binary_operator", None)] += weight
        for match in re.finditer(r"\.([A-Za-z]\w*)\b(?!\s*\()", shape):
            counts[(f".{match.group(1)}", "attribute_access",
                    match.group(1))] += weight
    return tuple(
        Fragment(shape=shape, kind=kind, attribute=attribute,
                 frequency=count)
        for (shape, kind, attribute), count in sorted(
            counts.items(), key=lambda item: (-item[1], item[0][0])))


def _reference(sources):
    from aurix.evaluation.slotfill import extract_mold
    seen = {}
    for source in sources:
        for line in source.splitlines():
            mold = extract_mold(line)
            if mold is not None:
                seen.setdefault(mold)
    molds = list(seen)
    frequencies = Counter()
    for source in sources:
        for line in source.splitlines():
            mold = extract_mold(line)
            if mold is not None:
                frequencies[mold] += 1
    slot_parts = {"{name}", "{number}", "{string}"}
    document_frequency = Counter()
    for mold in molds:
        document_frequency.update(frozenset(
            tok for part in mold.parts if part not in slot_parts
            for tok in re.findall(r"[A-Za-z_]\w*|[^\w\s]", part)))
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
        "fragments": _old_fragments(molds, frequencies),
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
    summary = {
        "molds": len(prepared.molds),
        "fragments": len(prepared.fragments),
        "reference_median_seconds": round(statistics.median(ref_times), 3),
        "prepare_median_seconds": round(statistics.median(new_times), 3),
        "prepare_ratio": round(
            statistics.median(new_times) / statistics.median(ref_times), 3)}
    checks = {
        "fields_equal": all(
            getattr(prepared, k) == reference[k] for k in reference),
        "prepare_faster": summary["prepare_ratio"] <= 0.85}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "verdict": verdict,
      "limit": "corpus50 local; referencia algoritmo antigo fiel; "
               "wall sem Pool, maquina compartilhada"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
