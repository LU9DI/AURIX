"""Run the pre-registered percent-equivalence gate.

Usage: PYTHONPATH=. python3 \
    research/retrieval-quality/run_percent_equivalence.py
"""

import json

from aurix.evaluation.percent_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
