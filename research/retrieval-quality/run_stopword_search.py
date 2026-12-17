"""Reproduce the pre-registered synthetic stopword-rescue gate."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from aurix.evaluation.stopword_search import evaluate

if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
