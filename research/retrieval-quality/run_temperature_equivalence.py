"""Run the pre-registered synthetic temperature gate.

PYTHONPATH=. python3 research/retrieval-quality/run_temperature_equivalence.py
"""

import json

from aurix.evaluation.temperature_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
