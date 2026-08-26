from __future__ import annotations

from us_infra_hub.catalog import SOURCES, get_source


def test_catalog_has_no_duplicate_ids() -> None:
    ids = [source.id for source in SOURCES]
    assert len(ids) == len(set(ids))


def test_catalog_entries_are_well_formed() -> None:
    for source in SOURCES:
        assert source.id
        assert source.name
        assert source.org
        assert source.tier in {"us-gov", "global-internet"}
        assert source.base_url.startswith("http")
        assert source.docs_url.startswith("http")
        assert source.auth in {
            "none",
            "apikey",
            "apikey-optional",
            "token",
            "credentials",
            "unknown",
        }


def test_get_source_roundtrip() -> None:
    source = get_source("ripestat")
    assert source is not None
    assert source.org == "RIPE NCC"
    assert get_source("does-not-exist") is None


def test_catalog_grows_toward_100() -> None:
    assert len(SOURCES) >= 25
