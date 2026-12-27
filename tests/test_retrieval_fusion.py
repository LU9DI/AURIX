from aurix.retrieval_fusion import CONFIG, rrf_fuse, weight_e5

def test_config_unica_congelada():
    assert CONFIG.same_lang_w_e5 == 0.8
    assert CONFIG.cross_lang_w_e5 == 1.0
    assert CONFIG.k == 60

def test_cross_lang_e5_puro():
    assert weight_e5("pt", "en") == 1.0
    assert rrf_fuse(["a", "b"], ["b", "c"], "pt", "en")[0] == "b"

def test_same_lang_rrf():
    assert weight_e5("pt", "pt") == 0.8
    assert rrf_fuse(["x", "a"], ["a"], "pt", "pt")[0] == "a"
