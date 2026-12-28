import importlib.util
import json
from pathlib import Path


def test_load_jsonl(tmp_path):
    spec = importlib.util.spec_from_file_location(
        "eval_belebele_product",
        Path(__file__).parents[1] / "scripts" / "eval_belebele_product.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = tmp_path / "x.jsonl"
    path.write_text(json.dumps({"a": 1}) + "\n\n" + json.dumps({"a": 2}),
                    encoding="utf-8")
    assert module.load_jsonl(path) == [{"a": 1}, {"a": 2}]
