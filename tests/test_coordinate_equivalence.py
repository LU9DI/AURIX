"""Coordinate-equivalence tests (plain asserts; no pytest
in the staging VM, runner executes these directly)."""

from aurix.coordinate_equivalence import (
    equivalent_forms, search_coordinate_equivalence,
    transformed_queries)
from aurix.evaluation.coordinate_equivalence import (
    GUARD_QUERIES, TinyIndex, run_gate)

DMS = "23°33'02\"S 46°38'00\"O"
DEC = "-23.5506 -46.6333"


def test_equivalent_forms_both_directions():
    from_dms = equivalent_forms(DMS)
    from_dec = equivalent_forms(DEC)
    assert from_dms and from_dms == from_dec
    assert "23 33 02 sul 46 38 00 oeste" in from_dms
    assert "23 5506 46 6333" in from_dms
    assert len(from_dms) <= 7


def test_pt_br_decimal_comma_and_hemisphere_words():
    forms = equivalent_forms("23,5506 sul 46,6333 oeste")
    assert "23 33 02 s 46 38 00 o" in forms
    assert "23 33 02 s 46 38 00 w" in forms  # W variant


def test_spelled_out_dms_query_rewrites_to_decimal():
    rewrites = transformed_queries(
        "coordenadas 23 graus 33 minutos 2 segundos sul "
        "46 graus 38 minutos 0 segundos oeste")
    assert any("23 5506 46 6333" in r for r in rewrites)
    assert all(r.startswith("coordenadas ") for r in rewrites)


def test_context_is_mandatory():
    assert transformed_queries(DMS) == ()
    assert transformed_queries(DEC) == ()
    assert transformed_queries(f"gps {DEC}") != ()


def test_guard_queries_all_refused():
    for query in GUARD_QUERIES:
        assert transformed_queries(query) == (), query


def test_extra_guards_refused():
    for query in (
            f"coordenadas {DMS} {DMS}",          # two pairs
            f"coordenadas {DMS} lote 42",        # leftover number
            "coordenadas -23.5506000 -46.6333",  # 7 places
            "coordenadas -95.0000 -46.6333",     # lat range
            "coordenadas -23.5506 -190.0000",    # lon range
            "preco 23.5506 46.6333 reais",       # no context
            "", "coordenadas", 42, None):
        assert transformed_queries(query) == (), query


def _index() -> TinyIndex:
    index = TinyIndex()
    for i in range(30):
        index.register(
            "syn", f"repeater-{i}",
            title="coordenadas coordenadas coordenadas",
            body="coordenadas registro")
    index.register("syn", "target", title="registro",
                   body=f"coordenadas {DEC}")
    return index


def test_rescue_only_when_and_empty_and_annotated():
    index = _index()
    hits = search_coordinate_equivalence(
        index, f"coordenadas {DMS}", limit=10)
    rescued = [h for h in hits
               if h["coordinate_equivalence"]]
    assert [h["id"] for h in rescued] == ["target"]
    assert rescued[0]["transformed_query"]
    assert len(rescued) <= 3  # floor(10*3/10) cap
    # Working AND query: untouched, no rescue annotation.
    hits = search_coordinate_equivalence(
        index, f"coordenadas {DEC}", limit=10)
    assert "target" in [h["id"] for h in hits]
    assert not any(h["coordinate_equivalence"] for h in hits)
    hits = search_coordinate_equivalence(
        index, f"coordenadas {DEC}", limit=10,
        candidates="and")
    assert [h["id"] for h in hits] == ["target"]


def test_validation():
    index = _index()
    for kwargs in ({"limit": 0}, {"limit": 101},
                   {"ranking": "x"}, {"candidates": "x"}):
        try:
            search_coordinate_equivalence(
                index, "coordenadas", **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(kwargs)


def test_synthetic_gate_passes():
    report = run_gate()
    assert report["pass"], report
    for arm in ("dms_query", "decimal_query"):
        assert report[arm]["delta"] >= 0.50
        assert report[arm]["only_baseline"] == 0
    for arm in ("correct", "nonsense", "guard"):
        assert report[arm]["identical"] == report[arm]["n"]


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items())
             if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"PASS {name}")
    print(f"{len(tests)}/{len(tests)} test functions pass "
          f"(incl. {len(GUARD_QUERIES)} guard cases)")
