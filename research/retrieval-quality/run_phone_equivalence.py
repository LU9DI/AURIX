"""Run the pre-registered synthetic phone-equivalence gate.

PYTHONPATH=. python3 research/retrieval-quality/run_phone_equivalence.py
"""

import json

from aurix.evaluation.phone_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
