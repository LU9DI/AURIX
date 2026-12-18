"""Run the pre-registered fraction-equivalence gate.

Usage: PYTHONPATH=. python3 \
    research/retrieval-quality/run_fraction_equivalence.py
"""

import json

from aurix.evaluation.fraction_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
