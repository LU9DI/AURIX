"""Validacao fail-fast SlotfillOptions (consolidacao API).

SlotfillOptions aceitava combinacao invalida (preset desconhecido,
preset+stub, batch_size fora de faixa, dois re-ranks, batch+late
slot) e o erro so aparecia no propose, depois de preparar corpus.
Evolucao: validador unico compartilhado __post_init__+propose
(mesmas regras/mensagens do propose hoje, sem restricao nova);
construir options invalido = ValueError imediato, kwargs soltos
seguem fail-closed no propose. Default intacto.

Gate fixado ANTES de implementar/rodar (2026-12-14): matriz
>=12 invalidos rejeitados na construcao E via kwargs no propose
(mesma mensagem), >=6 validos aceitos (incl. tripla
stub+batch25 e presets), e igualdade pareada options vs explicit
(stub+batch25+preparado, budget50) nas 3 instancias fresh r14.
PASSOU iff matriz completa E igualdade (verified/calls/launches/
rendered/effective). Miss=FALHOU; opt-in.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
from datetime import UTC, datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
NAME = "options-validation"
INVALID = [
    {"experimental_preset": "turbo"},
    {"experimental_preset": "batch25",
     "experimental_oracle_pytest_stub": True},
    {"experimental_preset": "head10_batch25",
     "experimental_kind_rr_head10": True},
    {"experimental_preset": "batch25", "oracle_batch_size": 50},
    {"oracle_batch_size": 0},
    {"oracle_batch_size": 51},
    {"max_candidates": 0},
    {"max_candidates": 301},
    {"rerank_pool_size": 0},
    {"rerank_depth_cap": -1},
    {"rerank_head_cap": -1},
    {"experimental_kind_rr_head10": True,
     "experimental_min_edit_rerank": True},
    {"experimental_oracle_batch": True,
     "experimental_strip_toggle_late_slot": True},
    {"max_candidates": True},
]
VALID = [
    {},
    {"experimental_oracle_pytest_stub": True,
     "experimental_oracle_batch": True, "oracle_batch_size": 25},
    {"experimental_preset": "batch25"},
    {"experimental_preset": "head10_batch25"},
    {"experimental_kind_rr_head10": True,
     "experimental_oracle_batch": True, "oracle_batch_size": 25},
    {"max_candidates": 1},
    {"oracle_batch_size": 50},
]
THRESHOLDS = {"invalid_cases": len(INVALID), "valid_cases": len(VALID),
  "gate": "all invalid rejected at construction and via kwargs with "
          "same message AND all valid accepted AND r14 paired equality",
  "fixed_before_running": "2026-12-14"}


def _fresh():
    p = pathlib.Path(__file__).parent / "kind_round_robin_fresh_e2e.py"
    s = importlib.util.spec_from_file_location(p.stem, p)
    m = importlib.util.module_from_spec(s)
    sys.modules[p.stem] = m
    s.loader.exec_module(m)
    return m.INSTANCES


def main():
    from aurix.evaluation.ige01 import SkillInstance
    from aurix.evaluation.slotfill import (
        SlotfillOptions, corpus_from_workspace, prepare_slotfill_corpus,
        propose_slotfill_repair)
    smoke = SkillInstance(
        instance_id="validation-smoke", module_name="candidate",
        source="def f(a, b):\n    return a - b\n",
        test_source="from candidate import f\n"
                    "def test_a():\n    assert f(1, 2) == 3\n")
    corpus = ["def g(a, b):\n    return a + b\n"]
    invalid_rows = []
    for case in INVALID:
        try:
            SlotfillOptions(**case)
            construction = None
        except ValueError as exc:
            construction = str(exc)
        try:
            propose_slotfill_repair(smoke, corpus, confirm=True, **case)
            kwargs = None
        except ValueError as exc:
            kwargs = str(exc)
        invalid_rows.append({
            "case": {k: str(v) for k, v in case.items()},
            "construction_error": construction,
            "kwargs_error": kwargs,
            "same_message": construction is not None
            and construction == kwargs})
    valid_ok = []
    for case in VALID:
        try:
            SlotfillOptions(**case)
            valid_ok.append(True)
        except ValueError:
            valid_ok.append(False)
    root = pathlib.Path(__file__).resolve().parents[2]
    prepared = prepare_slotfill_corpus(corpus_from_workspace(
        root, limit=50, exclude=["aurix/evaluation/slotfill.py",
                                 "aurix/evaluation/experimental_rerank.py"]))
    flags = {"experimental_oracle_pytest_stub": True,
             "experimental_oracle_batch": True, "oracle_batch_size": 25}
    rows = []
    for inst in _fresh():
        arms = {}
        for arm in ("explicit", "options"):
            if arm == "options":
                r = propose_slotfill_repair(
                    inst, prepared, confirm=True,
                    options=SlotfillOptions(max_candidates=50, **flags))
            else:
                r = propose_slotfill_repair(
                    inst, prepared, confirm=True,
                    max_candidates=50, **flags)
            arms[arm] = {
                "verified": r["status"] == "verified_proposal",
                "calls": r["candidates_tried"],
                "launches": r["oracle_subprocess_launches"],
                "rendered": [c["rendered"] for c in r["candidate_records"]],
                "effective": r["effective_options"]}
        rows.append({"instance_id": inst.instance_id, "arms": arms,
                     "equal": arms["explicit"] == arms["options"]})
    checks = {
        "invalid_all_rejected_same_message": all(
            r["same_message"] for r in invalid_rows),
        "valid_all_accepted": all(valid_ok),
        "r14_paired_equal": all(r["equal"] for r in rows)}
    verdict = "PASSOU" if all(checks.values()) else "FALHOU"
    summary = {"invalid_cases": len(INVALID), "valid_cases": len(VALID),
               "r14_n": len(rows),
               "r14_calls": sum(r["arms"]["explicit"]["calls"]
                                for r in rows),
               "r14_verified": sum(r["arms"]["explicit"]["verified"]
                                   for r in rows)}
    report = {"experiment": NAME,
      "generated_at": datetime.now(UTC).isoformat(),
      "thresholds": THRESHOLDS, "summary": summary, "checks": checks,
      "invalid_rows": invalid_rows, "rows": [
          {k: v for k, v in r.items() if k != "arms"} for r in rows],
      "verdict": verdict,
      "limit": "matriz de validacao + r14 n=3; regras espelham o "
               "propose pre-existente, sem restricao nova"}
    out = pathlib.Path(__file__).parent / f"results-{NAME}-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), checks, verdict)


if __name__ == "__main__":
    main()
