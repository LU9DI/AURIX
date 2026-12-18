"""Run the pre-registered synthetic calendar-period gate.

PYTHONPATH=. python3 research/retrieval-quality/run_calendar_period_equivalence.py
"""

import json

from aurix.evaluation.calendar_period_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
