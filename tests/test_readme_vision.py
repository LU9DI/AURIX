"""Launch-readiness guard: the recorded vision stays visible and honest.

The full vision record lives mid-README; the summary near the top must
keep naming its load-bearing parts (own internet, AEGIS as integrated
surface, offline brain / online arms, ACL/DTN) and its honest limit
(vision, not a current claim), so a future README edit cannot silently
drop or overclaim it.
"""

from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"


def _vision_summary() -> str:
    text = README.read_text(encoding="utf-8")
    start = text.index("## Vision\n")
    end = text.index("## Goal", start)
    return " ".join(text[start:end].split())


def test_vision_summary_precedes_goal_and_names_core_parts():
    summary = _vision_summary()
    for phrase in (
        "its own internet",
        "AEGIS as one integrated",
        "brain works offline",
        "arms go online",
        "sanitization before",
        "ACL/DTN",
        "talking to other AIs",
    ):
        assert phrase in summary, phrase


def test_vision_summary_keeps_honest_limit_and_full_record_link():
    summary = _vision_summary()
    assert "not a current claim" in summary
    assert "#vision-offline-first-peer-layer-no-central-api" in summary
    # The linked full record must still exist.
    assert "## Vision: offline-first peer layer (no central API)" in README.read_text(
        encoding="utf-8"
    )
