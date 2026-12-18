"""Run the pre-registered synthetic resolution gate.

PYTHONPATH=. python3 research/retrieval-quality/run_screen_resolution_equivalence.py
"""

import json

from aurix.evaluation.screen_resolution_equivalence import (
    evaluate)

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
