from __future__ import annotations

import numpy as np

from ace_siril.core.cache import LayerCacheStore


def test_layer_cache_is_lru_bounded_and_accounted() -> None:
    cache = LayerCacheStore(max_entries=2, max_bytes=64)
    first = np.zeros(8, dtype=np.float32)
    second = np.ones(8, dtype=np.float32)
    third = np.full(8, 2, dtype=np.float32)

    cache.put("first", first)
    cache.put("second", second)
    assert cache.get("first") is first
    cache.put("third", third)

    assert cache.get("second") is None
    assert cache.get("first") is first
    assert cache.get("third") is third
    assert cache.stats.entries == 2
    assert cache.stats.bytes == 64
    assert cache.stats.evictions == 1


def test_dispose_releases_entries() -> None:
    cache = LayerCacheStore()
    cache.put("value", np.zeros((4, 4), dtype=np.float32))

    cache.dispose()

    assert cache.stats.entries == 0
    assert cache.stats.bytes == 0
