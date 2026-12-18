"""Run the pre-registered synthetic plate-equivalence gate.

PYTHONPATH=. python3 research/retrieval-quality/run_plate_equivalence.py
"""

import json

from aurix.evaluation.plate_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
