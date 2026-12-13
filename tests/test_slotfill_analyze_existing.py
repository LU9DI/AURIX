import importlib.util, pathlib
spec=importlib.util.spec_from_file_location("an",pathlib.Path(__file__).parent.parent/"research/slotfill/analyze_existing.py")
an=importlib.util.module_from_spec(spec);spec.loader.exec_module(an)
def row(i,status,spec,n=300): return {"instance_id":i,"status":status,"spectrum_failing_tests":spec,"candidates_tried":n}
def test_existing_heldout_logs_show_fallback_headroom():
    rows=an.load(str(pathlib.Path(__file__).parent.parent/"research/slotfill/results-heldout*.json"))
    r=an.analyze(rows)
    assert r["spectrum_empty"]["verified"]==0 and r["spectrum_empty"]["rows"]>=10
    assert r["spectrum_nonempty"]["verified"]>=3 and r["fallback_headroom"]
    assert r["rows_with_rerank_fields"]==0  # rerank gain unmeasurable from logs
def test_no_headroom_when_empty_verifies():
    r=an.analyze([row("a","verified_proposal",0,10),row("b","budget_exhausted",1)])
    assert not r["fallback_headroom"]
