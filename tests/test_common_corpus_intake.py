"""Public consented corpus source: license filter, shard verification,
selection caps/dedup. Fixtures are labelled synthetic rows; no network,
no real corpus is created or claimed by these tests."""

import pytest

from aurix.evaluation.common_corpus_intake import (
    SHARD_SHA256,
    SHARD_SIZE,
    SourceError,
    license_allowed,
    scan_excluded,
    select_documents,
    verify_shard_bytes,
)


def _row(number, *, license_name="Public Domain", language="en",
         collection="gutenberg", open_type="OpenCulture",
         meta_tokens=200, words=120):
    text = " ".join(f"doc{number}word{i}" for i in range(words))
    return {"collection": collection, "open_type": open_type,
            "license": license_name, "language": language,
            "token_count": meta_tokens, "text": text}


@pytest.mark.parametrize("name", [
    "Public Domain", "US Federal Public Domain", "CC0 1.0",
    "CC-BY 4.0", "CC BY 3.0", "MIT", "Apache-2.0", "BSD-3-Clause",
    "ISC", "PSF-2.0", "Licence Ouverte 2.0", "ODC-BY 1.0",
    "Unlicense", "Zlib",
])
def test_permissive_licenses_allowed(name):
    assert license_allowed(name)


@pytest.mark.parametrize("name", [
    "CC-BY-SA 4.0", "CC BY-NC 4.0", "CC-BY-ND 4.0",
    "Creative Commons Attribution-ShareAlike 4.0",
    "GPL-3.0", "LGPL-2.1", "AGPL-3.0", "MPL-2.0", "EUPL-1.2",
    "", "unknown", "other", None, 42,
])
def test_copyleft_and_unknown_licenses_refused(name):
    assert not license_allowed(name)


def test_secret_and_email_scan():
    assert scan_excluded("token api_key=abc123 rest") == "secret-pattern"
    assert scan_excluded("-----BEGIN PRIVATE KEY-----") == "secret-pattern"
    assert scan_excluded("write to person@example.org please") \
        == "email-pattern"
    assert scan_excluded("ordinary public domain prose here") is None


def test_verify_shard_bytes_accepts_pinned():
    verify_shard_bytes(b"PAR1....", b"....PAR1", SHARD_SIZE, SHARD_SHA256)


@pytest.mark.parametrize("head,tail,size,sha,code", [
    (b"PAR1", b"PAR1", SHARD_SIZE - 1, SHARD_SHA256, "shard-size"),
    (b"PAR1", b"PAR1", SHARD_SIZE, "0" * 64, "shard-sha256"),
    (b"\x80\x04\x95\x00", b"PAR1", SHARD_SIZE, SHARD_SHA256, "shard-magic"),
    (b"PAR1", b"PK\x03\x04", SHARD_SIZE, SHARD_SHA256, "shard-magic"),
])
def test_verify_shard_bytes_refuses(head, tail, size, sha, code):
    with pytest.raises(SourceError, match=code):
        verify_shard_bytes(head, tail, size, sha)


def test_selection_filters_and_counters():
    rows = [
        _row(1),
        _row(2, license_name="CC-BY-SA 4.0"),
        _row(3, language="zh"),
        _row(4, meta_tokens=10),
        _row(5, meta_tokens=5000),
        _row(6, words=10),
        _row(7, words=900),
    ]
    kept, counters = select_documents(rows, target=10)
    assert len(kept) == 1
    assert counters["excluded_license"] == 1
    assert counters["excluded_language"] == 1
    assert counters["excluded_meta_tokens"] == 2
    assert counters["excluded_text_tokens"] == 2


def test_selection_exact_and_near_duplicate_dropped():
    base = _row(1)
    exact = dict(base)
    near = dict(base)
    near["text"] = base["text"] + " extra"
    kept, counters = select_documents(
        [base, exact, near, _row(2)], target=10)
    assert len(kept) == 2
    assert counters["excluded_exact_duplicate"] == 1
    assert counters["excluded_near_duplicate"] == 1


def test_selection_source_category_english_caps():
    rows = [_row(i) for i in range(50)]
    kept, counters = select_documents(rows, target=10)
    # source cap 30% of 10 = 3 binds first
    assert len(kept) == 3
    assert counters["excluded_source_cap"] == 47


def test_selection_diverse_rows_reach_target():
    rows = []
    for i in range(40):
        rows.append(_row(
            i, collection=f"collection-{i % 5}",
            open_type=f"Category{i % 4}",
            language=["pt", "en", "es", "fr"][i % 4]))
    kept, counters = select_documents(rows, target=20)
    assert len(kept) == 20
    assert counters["kept"] == 20
    assert {d["language"] for d in kept} == {"pt", "en", "es", "fr"}


def test_selection_secret_doc_excluded_not_cleaned():
    row = _row(1)
    row["text"] += " password=hunter2"
    kept, counters = select_documents([row, _row(2)], target=10)
    assert len(kept) == 1
    assert counters["excluded_secret-pattern"] == 1
    assert "hunter2" not in kept[0]["text"]


def test_kept_rows_carry_no_title_or_identifier():
    row = _row(1)
    row["title"] = "SENTINEL-TITLE"
    row["identifier"] = "SENTINEL-ID"
    kept, _ = select_documents([row], target=10)
    assert set(kept[0]) == {"source", "category", "language",
                            "license", "text"}


def test_language_names_and_code_languages_mapped():
    rows = [_row(1, language="Portuguese"), _row(2, language="English"),
            _row(3, language="Python"), _row(4, language="Chinese")]
    kept, counters = select_documents(rows, target=10)
    assert [d["language"] for d in kept] == ["pt", "en", "python"]
    assert counters["excluded_language"] == 1


def test_composite_license_with_unknown_component_refused():
    assert not license_allowed(
        "MIT, LicenseRef-scancode-unknown-license-reference")
    assert not license_allowed("ECL-2.0, Apache-2.0")
    assert license_allowed("Apache-2.0, MIT")


def test_composite_license_every_component_must_be_allowlisted():
    assert license_allowed("Apache-2.0, MIT")
    assert not license_allowed("LicenseRef-scancode-generic-cla, MIT")
    assert not license_allowed("MIT, curl")
    assert not license_allowed("BSD-4-Clause")
