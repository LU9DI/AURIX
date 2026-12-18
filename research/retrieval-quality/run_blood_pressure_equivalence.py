"""Run the pre-registered synthetic blood-pressure gate.

PYTHONPATH=. python3 research/retrieval-quality/run_blood_pressure_equivalence.py
"""

import json

from aurix.evaluation.blood_pressure_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
