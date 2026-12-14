"""Validacao kind-round-robin pool NOVO r14 (AEGIS), budget 50.

Pool r8-r13 reutilizado no PASSOU 5>4 (cfd1b81); aqui pool fresco nunca
medido nem calibrado. Regra de selecao declarada ANTES de extrair/rodar
(estatisticas apenas, sem inspecao de diff): oldest-first non-merge
AEGIS, regra r12 (producao .py nao tests/research, deleta 1-6, adiciona
<=40, arquivo de menor adicao do commit), primeiros 3 commits distintos
nao usados em r8-r13: b11b97a (route_selection.py 7+/1-), 846970d
(fairness_benchmark.py 6+/4-), 3c60b5c (concurrency_benchmark.py 2+/2-).
Sem nucleo defeituoso extraivel => divulgado e excluido (precedente r13).

Gate fixado ANTES de rodar (2026-12-14), mesmo do pool reutilizado,
default mesmo pool/budget/corpus50: PASSOU iff arm@50>default@50 AND
arm@25>=default@25 AND kind_seq difere em >=1 instancia. Miss=FALHOU;
opt-in, sem claim de default. Instancias preenchidas apos este commit.
"""
from __future__ import annotations
import json
import multiprocessing
import pathlib
import statistics
import sys
import time
from datetime import UTC, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from aurix.evaluation.ige01 import SkillInstance
BUDGET = 50
THRESHOLDS = {"budget": BUDGET, "arm": "kind_round_robin_pool100",
  "pool": "fresh r14 AEGIS b11b97a/846970d/3c60b5c (excl. sem nucleo)",
  "gate": "arm@50>default@50 AND arm@25>=default@25 AND kind_seq_differs>=1",
  "fixed_before_running": "2026-12-14"}
_SYMLINK_TEST = (
    "import os, pytest\nfrom {mod} import write_report\n"
    "def test_no_symlink(tmp_path):\n"
    "    target = tmp_path / 'target.txt'; target.write_text('keep')\n"
    "    link = tmp_path / 'out.json'; os.symlink(target, link)\n"
    "    with pytest.raises(OSError):\n        write_report(link, 'x')\n"
    "    assert target.read_text() == 'keep'\n"
    "    plain = tmp_path / 'plain.json'; write_report(plain, 'y')\n"
    "    assert 'y' in plain.read_text()\n")
INSTANCES: list[SkillInstance] = [
    SkillInstance(instance_id="aegis-route-output-symlink-b11b97a",
        module_name="aegis_route_output_target",
        source=("from pathlib import Path\n\n\n"
            "def write_report(output, encoded):\n"
            "    output.write_text(encoded, encoding='utf-8')\n"),
        test_source=_SYMLINK_TEST.format(mod="aegis_route_output_target")),
    SkillInstance(instance_id="aegis-stream-counts-846970d",
        module_name="aegis_stream_counts_target",
        source=("import argparse\n\n\n"
            "def _parse_stream_counts(value):\n"
            "    try:\n"
            "        counts = [int(piece.strip()) for piece in value.split(',') if piece.strip()]\n"
            "    except ValueError as exc:\n"
            "        raise argparse.ArgumentTypeError('stream counts must be comma-separated integers') from exc\n"
            "    if not counts or any(count < 1 or count > 32 for count in counts):\n"
            "        raise argparse.ArgumentTypeError('stream counts must be between 1 and 32')\n"
            "    if len(set(counts)) != len(counts):\n"
            "        raise argparse.ArgumentTypeError('stream counts must not contain duplicates')\n"
            "    return counts\n"),
        test_source=("import argparse, pytest\n"
            "from aegis_stream_counts_target import _parse_stream_counts\n"
            "def test_counts():\n"
            "    assert _parse_stream_counts('1,2') == [1, 2]\n"
            "    for bad in ('1,,2', '+1', '1_0', ''):\n"
            "        with pytest.raises(argparse.ArgumentTypeError):\n"
            "            _parse_stream_counts(bad)\n")),
    # Mesmo mecanismo symlink de b11b97a (divulgado); helper do commit
    # como scaffold verbatim sem docstring, linha defeituosa verbatim.
    SkillInstance(instance_id="aegis-bench-output-symlink-3c60b5c",
        module_name="aegis_bench_output_target",
        source=("import os\nfrom pathlib import Path\n\n\n"
            "def write_output_text(path, rendered):\n"
            "    path.parent.mkdir(parents=True, exist_ok=True)\n"
            "    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_NOFOLLOW', 0)\n"
            "    try:\n        fd = os.open(path, flags, 0o600)\n"
            "    except OSError as exc:\n"
            "        raise ValueError(f'output path cannot be opened safely: {path}') from exc\n"
            "    with os.fdopen(fd, 'w', encoding='utf-8') as stream:\n"
            "        stream.write(rendered + '\\n')\n\n\n"
            "def write_report(output, rendered):\n"
            "    output.parent.mkdir(parents=True, exist_ok=True)\n"
            "    output.write_text(rendered + '\\n', encoding='utf-8')\n"),
        test_source=_SYMLINK_TEST.format(mod="aegis_bench_output_target")
            .replace("pytest.raises(OSError)", "pytest.raises((OSError, ValueError))")),
]
def _run(job):
    instance, arm = job
    from aurix.evaluation.slotfill import corpus_from_workspace, propose_slotfill_repair
    root = pathlib.Path(__file__).resolve().parents[2]
    corpus = corpus_from_workspace(root, limit=50, exclude=[
        "aurix/evaluation/slotfill.py", "aurix/evaluation/experimental_rerank.py"])
    t = time.perf_counter()
    r = propose_slotfill_repair(instance, corpus, confirm=True,
        max_candidates=BUDGET, experimental_kind_round_robin=(arm == "arm"))
    return {"instance_id": instance.instance_id, "arm": arm,
      "verified": r["status"] == "verified_proposal",
      "oracle_calls": r["candidates_tried"],
      "kind_seq": [c["kind"] for c in r["candidate_records"]],
      "proposal_kind": r.get("proposal_kind"),
      "wall_seconds": round(time.perf_counter() - t, 3)}
def main():
    jobs = [(i, a) for i in INSTANCES for a in ("default", "arm")]
    ckpt = pathlib.Path(__file__).parent / ".kind_round_robin_fresh-checkpoint.jsonl"
    done = {}
    if ckpt.exists():
        for line in ckpt.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[(r["instance_id"], r["arm"])] = r
    todo = [j for j in jobs if (j[0].instance_id, j[1]) not in done]
    print(f"resume: {len(done)} done, {len(todo)} todo", flush=True)
    with multiprocessing.get_context("fork").Pool(4) as w, ckpt.open("a", encoding="utf-8") as fh:
        for row in w.imap_unordered(_run, todo):
            done[(row["instance_id"], row["arm"])] = row
            fh.write(json.dumps(row) + "\n")
            fh.flush()
            print("done", row["instance_id"], row["arm"], row["verified"],
                  row["oracle_calls"], len(done), flush=True)
    rows = [done[(j[0].instance_id, j[1])] for j in jobs]
    def summ(arm):
        rs = [r for r in rows if r["arm"] == arm]
        return {"n": len(rs),
          "verified_at_25": sum(r["verified"] and r["oracle_calls"] <= 25 for r in rs),
          "verified_at_50": sum(r["verified"] for r in rs),
          "total_oracle_calls": sum(r["oracle_calls"] for r in rs),
          "median_wall_seconds": statistics.median(r["wall_seconds"] for r in rs)}
    d, a = summ("default"), summ("arm")
    differs = sum(1 for i in INSTANCES
        if done[(i.instance_id, "arm")]["kind_seq"] != done[(i.instance_id, "default")]["kind_seq"])
    verdict = "PASSOU" if (a["verified_at_50"] > d["verified_at_50"]
        and a["verified_at_25"] >= d["verified_at_25"] and differs >= 1) else "FALHOU"
    report = {"experiment": "kind-round-robin-pool100-fresh-r14-budget50",
      "generated_at": datetime.now(UTC).isoformat(), "thresholds": THRESHOLDS,
      "rows": rows, "summary": {"default": d, "arm": a,
        "kind_seq_differs_instances": differs}, "verdict": verdict,
      "limit": "fresh pool, never measured/calibrated; n small"}
    out = pathlib.Path(__file__).parent / "results-kind-round-robin-fresh-r14-2026-12-14.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"]), verdict)
if __name__ == "__main__":
    main()
