"""Run the pre-registered synthetic PT morphology gate.

Protocol and frozen gate: docs/PT_MORPHOLOGY.md.  Prints JSON.
"""

from __future__ import annotations

import json

from aurix.evaluation.pt_morphology import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
