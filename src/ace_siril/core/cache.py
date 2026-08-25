"""Bounded disposable cache for numerical ACE layer maps."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Hashable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ..models import AdvancedParameters, SourceIdentity


@dataclass(frozen=True)
class LayerCacheKey:
    """All source and parameter identity needed to reuse a layer cache."""

    source_fingerprint: str
    width: int
    height: int
    sample_scale: float
    texture_mode: str
    clarity_mode: str
    dehaze_mode: str
    advanced: tuple[float | str, ...]
    stars_active: bool


@dataclass(frozen=True)
class CacheStats:
    entries: int
    bytes: int
    hits: int
    misses: int
    evictions: int


def layer_cache_key(
    identity: SourceIdentity,
    advanced: AdvancedParameters,
    *,
    sample_scale: float,
    texture_mode: str,
    clarity_mode: str,
    dehaze_mode: str,
    stars_active: bool,
) -> LayerCacheKey:
    """Construct a deterministic key without retaining source pixels."""

    advanced_values = tuple(
        getattr(advanced, name)
        for name in (
            "texture_scale",
            "clarity_scale",
            "clarity_response",
            "dehaze_veil_size",
            "dehaze_veil_strength",
            "dehaze_highlight_protect",
            "dehaze_compact_protect",
            "dehaze_veil_confidence",
            "dehaze_color_restore",
            "dehaze_haze_add_back",
            "sky_protection_strength",
            "dark_patch_guard_strength",
            "star_protection_strength",
            "halo_protection_strength",
            "protection_softness",
            "overall_protection_strength",
        )
    )
    return LayerCacheKey(
        source_fingerprint=identity.pixel_fingerprint,
        width=identity.width,
        height=identity.height,
        sample_scale=round(float(sample_scale), 6),
        texture_mode=texture_mode,
        clarity_mode=clarity_mode,
        dehaze_mode=dehaze_mode,
        advanced=advanced_values,
        stars_active=stars_active,
    )


def _array_bytes(value: Any, seen: set[int] | None = None) -> int:
    visited = seen if seen is not None else set()
    identity = id(value)
    if identity in visited:
        return 0
    visited.add(identity)
    if isinstance(value, np.ndarray):
        return int(value.nbytes)
    if hasattr(value, "__dataclass_fields__"):
        return sum(
            _array_bytes(getattr(value, name), visited)
            for name in value.__dataclass_fields__
        )
    if isinstance(value, dict):
        return sum(_array_bytes(item, visited) for item in value.values())
    if isinstance(value, (tuple, list)):
        return sum(_array_bytes(item, visited) for item in value)
    return 0


class LayerCacheStore:
    """Small LRU store with explicit memory accounting and disposal."""

    def __init__(
        self, *, max_entries: int = 2, max_bytes: int = 768 * 1024 * 1024
    ) -> None:
        if max_entries < 1 or max_bytes < 1:
            raise ValueError("cache limits must be positive")
        self.max_entries = int(max_entries)
        self.max_bytes = int(max_bytes)
        self._entries: OrderedDict[Hashable, tuple[Any, int]] = OrderedDict()
        self._bytes = 0
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def get(self, key: Hashable) -> Any | None:
        item = self._entries.get(key)
        if item is None:
            self._misses += 1
            return None
        self._hits += 1
        self._entries.move_to_end(key)
        return item[0]

    def put(self, key: Hashable, value: Any) -> None:
        size = _array_bytes(value)
        if key in self._entries:
            _, previous_size = self._entries.pop(key)
            self._bytes -= previous_size
        self._entries[key] = (value, size)
        self._bytes += size
        while len(self._entries) > self.max_entries or self._bytes > self.max_bytes:
            _, (_, removed_size) = self._entries.popitem(last=False)
            self._bytes -= removed_size
            self._evictions += 1

    def clear(self) -> None:
        self._entries.clear()
        self._bytes = 0

    def dispose(self) -> None:
        """Release references held by the cache."""

        self.clear()

    @property
    def stats(self) -> CacheStats:
        return CacheStats(
            entries=len(self._entries),
            bytes=self._bytes,
            hits=self._hits,
            misses=self._misses,
            evictions=self._evictions,
        )


__all__ = ["CacheStats", "LayerCacheKey", "LayerCacheStore", "layer_cache_key"]
