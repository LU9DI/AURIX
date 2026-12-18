"""Run the pre-registered synthetic collective-quantity gate."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aurix.evaluation.collective_quantity_equivalence import run_gate

if __name__ == "__main__":
    report = run_gate()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["pass"] else 1)
