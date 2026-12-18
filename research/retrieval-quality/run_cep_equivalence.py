"""Run the pre-registered synthetic CEP-equivalence gate.

PYTHONPATH=. python3 research/retrieval-quality/run_cep_equivalence.py
"""

import json

from aurix.evaluation.cep_equivalence import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, sort_keys=True))
