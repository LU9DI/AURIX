"""Run the pre-registered synthetic DOI-equivalence gate.

PYTHONPATH=. python3 research/retrieval-quality/run_doi_equivalence.py
"""

import json

from aurix.evaluation.doi_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
