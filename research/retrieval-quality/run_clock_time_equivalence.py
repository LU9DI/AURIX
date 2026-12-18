"""Run the pre-registered synthetic clock-time gate.

PYTHONPATH=. python3 research/retrieval-quality/run_clock_time_equivalence.py
"""

import json

from aurix.evaluation.clock_time_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
