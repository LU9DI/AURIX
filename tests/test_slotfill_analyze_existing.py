import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location(
    "an",
    pathlib.Path(__file__).parent.parent / "research/slotfill/analyze_existing.py",
)
an = importlib.util.module_from_spec(spec)
spec.loader.exec_module(an)


def row(i, status, spectrum, n=300):
    return {
        "instance_id": i,
        "status": status,
        "spectrum_failing_tests": spectrum,
        "candidates_tried": n,
    }


def test_existing_heldout_logs_show_fallback_headroom():
    base = pathlib.Path(__file__).parent.parent / "research/slotfill"
    r = an.analyze(an.load(str(base / "results-heldout*.json")))
    assert r["spectrum_empty"]["verified"] == 0
    assert r["spectrum_empty"]["rows"] >= 10
    assert r["spectrum_nonempty"]["verified"] >= 3
    assert r["fallback_headroom"]
    # Rerank gain is unmeasurable from current logs: no candidate fields.
    assert r["rows_with_rerank_fields"] == 0


def test_no_headroom_when_empty_verifies():
    r = an.analyze(
        [row("a", "verified_proposal", 0, 10), row("b", "budget_exhausted", 1)]
    )
    assert not r["fallback_headroom"]


def test_new_candidate_records_count_as_rerank_fields():
    r = an.analyze([dict(row("a", "verified_proposal", 1, 3),
                         candidate_records=[{"score": 0.0, "correct": True, "cost": 1.0}])])
    assert r["rows_with_rerank_fields"] == 1
