"""Runner: pre-registered bike-rim synthetic gate."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from aurix.evaluation.bike_rim_equivalence import run_gate
if __name__ == '__main__':
    print(json.dumps(run_gate(), indent=2))
