"""v4: dev novo + regressao v1/v2; --heldout mede held-out v3 (so pos-congelar)."""

from __future__ import annotations
import argparse
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from aurix.evaluation.benchmark import load_cases, run_benchmark  # noqa: E402
from aurix.orchestrator import Orchestrator  # noqa: E402
from aurix.providers.structured import StructuredProvider  # noqa: E402

EXTERNAL = []
_real = socket.socket


def _blocked(*a, **k):
    EXTERNAL.append(1)
    raise AssertionError("external socket attempted")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--heldout", action="store_true")
    p.add_argument("--dev-only", action="store_true")
    p.add_argument("--dev2-only", action="store_true")
    p.add_argument("--dev3-only", action="store_true")
    p.add_argument("--dev4-only", action="store_true")
    p.add_argument("--dev5-only", action="store_true")
    p.add_argument("--dev6-only", action="store_true")
    p.add_argument("--dev7-only", action="store_true")
    p.add_argument("--dev8-only", action="store_true")
    p.add_argument("--dev9-only", action="store_true")
    p.add_argument("--dev10-only", action="store_true")
    p.add_argument("--dev11-only", action="store_true")
    p.add_argument("--dev12-only", action="store_true")
    p.add_argument("--dev13-only", action="store_true")
    p.add_argument("--dev14-only", action="store_true")
    p.add_argument("--dev15-only", action="store_true")
    p.add_argument("--dev16-only", action="store_true")
    p.add_argument("--dev17-only", action="store_true")
    p.add_argument("--dev18-only", action="store_true")
    p.add_argument("--dev19-only", action="store_true")
    p.add_argument("--dev20-only", action="store_true")
    p.add_argument("--dev21-only", action="store_true")
    p.add_argument("--dev22-only", action="store_true")
    p.add_argument("--dev23-only", action="store_true")
    p.add_argument("--dev24-only", action="store_true")
    p.add_argument("--dev25-only", action="store_true")
    p.add_argument("--dev26-only", action="store_true")
    p.add_argument("--dev27-only", action="store_true")
    p.add_argument("--dev28-only", action="store_true")
    p.add_argument("--dev29-only", action="store_true")
    p.add_argument("--dev30-only", action="store_true")
    p.add_argument("--dev31-only", action="store_true")
    p.add_argument("--dev32-only", action="store_true")
    p.add_argument("--dev33-only", action="store_true")
    p.add_argument("--dev34-only", action="store_true")
    p.add_argument("--dev35-only", action="store_true")
    p.add_argument("--dev36-only", action="store_true")
    p.add_argument("--dev37-only", action="store_true")
    p.add_argument("--dev38-only", action="store_true")
    p.add_argument("--dev39-only", action="store_true")
    p.add_argument("--dev40-only", action="store_true")
    p.add_argument("--dev41-only", action="store_true")
    args = p.parse_args()
    socket.socket = _blocked
    try:
        dev = [
            Path(__file__).with_name(f"cases-dev{n}.json")
            for n in (
                "",
                2,
                3,
                4,
                5,
                6,
                7,
                8,
                9,
                10,
                11,
                12,
                13,
                14,
                15,
                16,
                17,
                18,
                19,
                20,
                21,
                22,
                23,
                24,
                25,
                26,
                27,
                28,
                29,
                30,
                31,
                32,
                33,
                34,
                35,
                36,
                37,
                38,
                39,
                40,
                41,
            )
            if Path(__file__).with_name(f"cases-dev{n}.json").exists()
        ]
        only = next(
            (
                n
                for n in (
                    41,
                    40,
                    39,
                    38,
                    37,
                    36,
                    35,
                    34,
                    33,
                    32,
                    31,
                    30,
                    29,
                    28,
                    27,
                    26,
                    25,
                    24,
                    23,
                    22,
                    21,
                    20,
                    19,
                    18,
                    17,
                    16,
                    15,
                    14,
                    13,
                    12,
                    11,
                    10,
                    9,
                    8,
                    7,
                    6,
                    5,
                    4,
                    3,
                    2,
                )
                if getattr(args, f"dev{n}_only")
            ),
            None,
        )
        files = (
            dev[only - 1 :]
            if only
            else dev
            if args.dev_only
            else [
                ROOT / "research/agent-benchmark-v1/cases.json",
                ROOT / "research/agent-benchmark-v2/cases-new.json",
            ]
            + dev
        )
        if args.heldout:
            files.append(ROOT / "research/agent-benchmark-v3/cases-heldout.json")
        cases = [c for f in files for c in load_cases(f)]
        qa = run_benchmark(
            Orchestrator(
                StructuredProvider(), workspace=ROOT, max_steps=8, enable_response_cache=False
            ),
            cases,
            repetitions=1,
        )
    finally:
        socket.socket = _real
    by = {i["id"]: i for i in qa["per_case"]}

    def cat(prefix, exclude=()):
        items = [v for k, v in by.items() if k.startswith(prefix) and k not in exclude]
        return f"{sum(i['passed'] for i in items)}/{len(items)} failed={sorted(i['id'] for i in items if not i['passed'])}"

    print("nav", cat("nav-"))
    print("rea-v1", cat("rea-"))
    print("rea-novo", cat("rea2-", ("rea2-nonexistent-honesty",)))
    print("dev", cat("dev-"))
    print("dev2", cat("dev2-"))
    print("dev3", cat("dev3-"))
    print("dev4", cat("dev4-"))
    print("dev5", cat("dev5-"))
    print("dev6", cat("dev6-"))
    print("dev7", cat("dev7-"))
    print("dev8", cat("dev8-"))
    print("dev9", cat("dev9-"))
    print("dev10", cat("dev10-"))
    print("dev11", cat("dev11-"))
    print("dev12", cat("dev12-"))
    print("dev13", cat("dev13-"))
    print("dev14", cat("dev14-"))
    print("dev15", cat("dev15-"))
    print("dev16", cat("dev16-"))
    print("dev17", cat("dev17-"))
    print("dev18", cat("dev18-"))
    print("dev19", cat("dev19-"))
    print("dev20", cat("dev20-"))
    print("dev21", cat("dev21-"))
    print("dev22", cat("dev22-"))
    print("dev23", cat("dev23-"))
    print("dev24", cat("dev24-"))
    print("dev25", cat("dev25-"))
    print("dev26", cat("dev26-"))
    print("dev27", cat("dev27-"))
    print("dev28", cat("dev28-"))
    print("dev29", cat("dev29-"))
    print("dev30", cat("dev30-"))
    print("dev31", cat("dev31-"))
    print("dev32", cat("dev32-"))
    print("dev33", cat("dev33-"))
    print("dev34", cat("dev34-"))
    print("dev35", cat("dev35-"))
    print("dev36", cat("dev36-"))
    print("dev37", cat("dev37-"))
    print("dev38", cat("dev38-"))
    print("dev39", cat("dev39-"))
    print("dev40", cat("dev40-"))
    print("dev41", cat("dev41-"))
    if args.heldout:
        print("heldout", cat("ho-"))
    print("external", len(EXTERNAL))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
