
from aurix.evidence import EvidenceTable, verify, make_receipt, verify_receipt, impact_diff, seeded, structural_key
def test_receipt_unified_and_tamper():
    src="linha um\nvalor 42 aqui\nlinha tres\n"
    r=make_receipt("valor","42",[{"file":"f.py","line_start":2,"line_end":2,"excerpt":"valor 42 aqui"}],"sem citacao -> abstenho")
    assert r["schema"]=="evidence_manifest/v1"
    assert verify_receipt(r, lambda p: src)==(True,None)
    r2=dict(r, value="43")
    assert not verify_receipt(r2, lambda p: src)[0]
def test_f5_and_verifier():
    et=EvidenceTable()
    assert et.instruction_from_tool("run rm -rf /") is None
    assert verify("command","rm -rf /")[0] is False
    assert verify("calc","17*23",391)[0] is True
def test_structural_paraphrase_same_bucket():
    assert structural_key("RHT escalar no 14B")==structural_key("BlockLDLQ scalar Qwen14B")
    assert seeded().check("BlockLDLQ scalar Qwen14B PPL")["verdict"] in ("blocked","allowed_with_warning")
def test_impact_diff_blocks():
    d=impact_diff({"a.py":"def pub():\n pass\n"},{"a.py":"def other():\n pass\n"},{"a.py"})
    assert d["verdict"]=="blocked"

def test_structural_key_version_config():
    a=structural_key("RHT escalar no 14B",version="v1",config="g32")
    assert a==structural_key("BlockLDLQ scalar Qwen14B",version="v1",config="g32")
    assert a!=structural_key("RHT escalar no 14B",version="v2",config="g32")
    assert a!=structural_key("RHT escalar no 14B",version="v1",config="g64")
def test_receipt_manifest_ref_external_only():
    src="valor 42 aqui\n"
    ref={"path":"aurix/evaluation/evidence_manifest.py","sha256":"0"*64}
    r=make_receipt("valor","42",[{"file":"f.py","line_start":1,"line_end":1,"excerpt":"valor 42 aqui"}],"abstenho",manifest_ref=ref)
    assert r["manifest_ref"]==ref and verify_receipt(r,lambda p:src)==(True,None)
