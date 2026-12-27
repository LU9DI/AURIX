import absent_cobertura as ac


def test_facets_entity_number_content():
    f = ac.facets("Qual foi a população de São Paulo em 2020?")
    kinds = {(x["tok"], x["kind"]) for x in f}
    assert ("2020", "number") in kinds
    assert any(k == "entity" for _, k in kinds)
    assert all(len(x["key"]) <= 4 or not x["tok"].isalpha() for x in f)


def test_coverage_full_vs_missing():
    facs = ac.facets("população de Lisboa em 2020")
    corpus = {
        "df": {f["key"]: 5 for f in facs},
        "n_docs": 100,
        "best_doc_cov": 1.0,
        "all_one_doc": True,
    }
    full = ac.coverage_features(facs, ["A população de Lisboa em 2020 cresceu."], corpus)
    empty = ac.coverage_features(facs, ["Texto sem relacao alguma."], corpus)
    i = ac.FEATURES.index("cov_union_top10")
    assert full[i] == 1.0 and empty[i] < full[i]
    assert full[ac.FEATURES.index("missing_mandatory_top10")] == 0.0
    assert empty[ac.FEATURES.index("missing_mandatory_top10")] == 1.0


def test_corpus_df0_is_negative_evidence():
    facs = ac.facets("zxqwkj inexistente")
    corpus = {
        "df": {f["key"]: 0 for f in facs},
        "n_docs": 10,
        "best_doc_cov": 0.0,
        "all_one_doc": False,
    }
    x = ac.coverage_features(facs, ["outro texto"], corpus)
    assert x[ac.FEATURES.index("corpus_frac_df0")] == 1.0


def test_belebele_corpus_absent_excludes_relevant():
    facs = {"q": ac.facets("accordion right hand")}
    passages = {"rel": "accordion right hand technique", "other": "cooking recipes"}
    stats = ac.corpus_stats_belebele(facs, passages, {"q": {"rel"}})
    assert stats[("q", False)]["best_doc_cov"] == 1.0
    assert stats[("q", True)]["best_doc_cov"] == 0.0
    assert all(v == 0 for v in stats[("q", True)]["df"].values())


def test_scan_quati_small(tmp_path):
    p = tmp_path / "c.tsv"
    p.write_text(
        "d1\tpopulação de Lisboa em 2020\nd2\toutra coisa qualquer\nd3\tLisboa capital europeia\n",
        encoding="utf-8",
    )
    facs = {"q": ac.facets("população de Lisboa em 2020")}
    stats, texts, n = ac.scan_quati_corpus(p, facs, {"q": {"d1"}}, {"d1", "d2"})
    assert n == 3 and "d1" in texts
    assert stats[("q", False)]["all_one_doc"] is True
    assert stats[("q", True)]["all_one_doc"] is False
    df_absent = stats[("q", True)]["df"]
    assert df_absent[ac.facet_key("lisboa")] == 1  # d3 permanece
    assert df_absent["2020"] == 0
