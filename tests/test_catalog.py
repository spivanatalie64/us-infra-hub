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
        assert source.base_url.startswith(("http", "wss"))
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
    assert len(SOURCES) >= 150


def test_statuspage_family_uses_shared_platform() -> None:
    statuspages = [s for s in SOURCES if "Atlassian Statuspage" in s.notes]
    assert len(statuspages) >= 30
    for source in statuspages:
        assert "/api/v2" in source.base_url


def test_env_keys_unique_per_source() -> None:
    seen: dict[str, str] = {}
    for source in SOURCES:
        for key in source.env_keys:
            if key == "DATA_GOV_API_KEY":
                continue
            assert key not in seen, f"{key} claimed by {seen[key]} and {source.id}"
            seen[key] = source.id


def test_no_duplicate_base_urls_for_distinct_orgs() -> None:
    bases = [source.base_url for source in SOURCES]
    assert len(bases) == len(set(bases)), "duplicate base_url entries"
