"""Opt-in screen-resolution equivalence (shadow only)."""

import pytest

from aurix.content_index import ContentIndex
from aurix.evaluation.screen_resolution_equivalence import (
    evaluate)
from aurix.screen_resolution_equivalence import (
    equivalent_forms,
    search_screen_resolution_equivalence,
    transformed_queries)


def test_label_name_and_dims_are_the_same_resolution():
    forms = equivalent_forms("1080p")
    assert "1920x1080" in forms and "1920 1080" in forms
    assert "full hd" in forms and "fhd" in forms
    assert equivalent_forms("1920x1080") == forms
    assert equivalent_forms("1920 por 1080") == forms
    assert equivalent_forms("1920×1080") == forms
    assert equivalent_forms("full hd") == forms
    assert equivalent_forms("4k") == equivalent_forms("2160p")
    assert "3840x2160" in equivalent_forms("4k")


def test_context_is_required_for_queries():
    assert transformed_queries("1080p") == ()
    assert transformed_queries("4k corrida") == ()
    assert transformed_queries("hd externo") == ()
    out = transformed_queries("monitor 1080p")
    assert "monitor 1920x1080" in out
    assert "monitor full hd" in out
    assert "monitor 1080p" not in out
    # Accented context folds.
    assert transformed_queries("televisão 4k") != ()
    assert transformed_queries("resolução full hd") != ()


def test_dims_query_rewrites_to_name_and_label():
    out = transformed_queries("tv 3840x2160")
    assert "tv 4k" in out and "tv 2160p" in out
    assert "tv uhd" in out


@pytest.mark.parametrize("query", [
    "monitor 2k",               # ambiguous marketing label
    "tv wqhd",                  # ultrawide vs QHD
    "monitor 480p",             # 640x480 vs 854x480
    "monitor 1080i",            # interlaced is not 1080p
    "monitor 900p",             # off-table label
    "monitor 1920x1200",        # off-table pair (WUXGA)
    "monitor 1080x1920",        # portrait swap
    "monitor 4096x2160",        # DCI 4K, not consumer 4k
    "monitor 1920x1080x60",     # chained
    "monitor 4k 3840x2160",     # two resolutions
    "monitor 01280x720",        # leading-zero code
    "monitor -1920x1080",
    "monitor 1920,5x1080",      # decimal
    "monitor 1080p60",          # glued refresh rate
    "monitor sd",
    "monitor novo",             # no resolution
])
def test_guards_refuse(query):
    assert transformed_queries(query) == ()


def test_equivalent_forms_refuses_garbage():
    for bad in ("", "monitor", "1080", "2k", "abc", None,
                1080):
        assert equivalent_forms(bad) == ()


def _index() -> ContentIndex:
    index = ContentIndex()
    index.register("syn", "target", title="1920x1080 monitor",
                   body="monitor registro")
    for i in range(15):
        index.register("syn", f"rep-{i}",
                       title="monitor monitor monitor",
                       body="monitor aparelho modelo")
    return index


def test_rescue_is_additive_capped_and_annotated():
    index = _index()
    hits = search_screen_resolution_equivalence(
        index, "monitor 1080p", limit=10)
    rescued = [h for h in hits
               if h["screen_resolution_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"].startswith(
        "monitor ")
    assert len(hits) == 10
    assert all(h["transformed_query"] is None
               for h in hits
               if not h["screen_resolution_equivalence"])


def test_working_and_query_is_untouched():
    index = _index()
    base = index.search("monitor 1920x1080", limit=10)
    hits = search_screen_resolution_equivalence(
        index, "monitor 1920x1080", limit=10)
    assert [h["id"] for h in hits] == [h["id"] for h in base]
    assert not any(h["screen_resolution_equivalence"]
                   for h in hits)


def test_validation():
    index = _index()
    with pytest.raises(ValueError):
        search_screen_resolution_equivalence(index, 1080)
    with pytest.raises(ValueError):
        search_screen_resolution_equivalence(
            index, "monitor", limit=0)
    with pytest.raises(ValueError):
        search_screen_resolution_equivalence(
            index, "monitor", ranking="nope")
    assert search_screen_resolution_equivalence(
        index, "") == []


def test_pre_registered_gate_passes():
    out = evaluate()
    assert out["gate_pass"] is True
    for arm in ("label_query", "dims_query", "name_query"):
        assert out[f"{arm}_delta"] >= 0.50
        assert out[f"{arm}_only_baseline"] == 0
