from __future__ import annotations

import pytest

from us_infra_hub.cache import Cache, make_key


def test_put_get_roundtrip(hub_cache: object) -> None:
    cache = Cache()
    key = make_key(["src", "1.2.3.4"])
    assert cache.get(key) == (None, False)
    cache.put(key, {"a": 1})
    value, hit = cache.get(key)
    assert hit is True
    assert value == {"a": 1}


def test_expiry(hub_cache: object, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = Cache()
    key = make_key(["x"])
    cache.put(key, [1, 2], ttl=50)
    real_time = __import__("time").time

    monkeypatch.setattr("us_infra_hub.cache.time.time", lambda: real_time() + 100)
    value, hit = cache.get(key)
    assert hit is False
    assert value is None


def test_distinct_keys(hub_cache: object) -> None:
    cache = Cache()
    cache.put(make_key(["a"]), 1)
    cache.put(make_key(["b"]), 2)
    assert cache.get(make_key(["a"])) == (1, True)
    assert cache.get(make_key(["b"])) == (2, True)


@pytest.mark.parametrize(
    ("parts",),
    [(["ip", "8.8.8.8"],), (["point", 47.6, -117.4],)],
)
def test_make_key_stable(parts: list[object]) -> None:
    assert make_key(parts) == make_key(list(parts))
