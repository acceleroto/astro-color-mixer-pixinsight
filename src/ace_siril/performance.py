"""Analytical and measured memory-budget helpers for large Siril images."""

from __future__ import annotations

from dataclasses import dataclass

IMX571_WIDTH = 6252
IMX571_HEIGHT = 4176
DEFAULT_MEMORY_BUDGET_BYTES = 5 * 1024**3 // 2


@dataclass(frozen=True)
class MemoryBudgetReport:
    width: int
    height: int
    source_bytes: int
    map_bytes: int
    estimated_peak_bytes: int
    budget_bytes: int
    map_count: int
    within_budget: bool


def image_bytes(
    width: int, height: int, channels: int = 1, bytes_per_sample: int = 4
) -> int:
    return (
        max(1, int(width))
        * max(1, int(height))
        * max(1, int(channels))
        * max(1, int(bytes_per_sample))
    )


def estimate_memory_budget(
    width: int,
    height: int,
    *,
    map_count: int = 22,
    temporary_map_count: int = 6,
    budget_bytes: int = DEFAULT_MEMORY_BUDGET_BYTES,
) -> MemoryBudgetReport:
    """Estimate source, cache, and temporary float32 working-set cost."""

    source = image_bytes(width, height, channels=3)
    maps = image_bytes(width, height, channels=1) * max(0, int(map_count))
    temporary = image_bytes(width, height, channels=1) * max(
        0, int(temporary_map_count)
    )
    peak = source + maps + temporary
    return MemoryBudgetReport(
        width=int(width),
        height=int(height),
        source_bytes=source,
        map_bytes=maps,
        estimated_peak_bytes=peak,
        budget_bytes=int(budget_bytes),
        map_count=int(map_count),
        within_budget=peak <= budget_bytes,
    )


def format_bytes(value: int) -> str:
    amount = float(value)
    for suffix in ("B", "KiB", "MiB", "GiB"):
        if amount < 1024 or suffix == "GiB":
            return f"{amount:.1f} {suffix}"
        amount /= 1024
    return f"{amount:.1f} GiB"


__all__ = [
    "DEFAULT_MEMORY_BUDGET_BYTES",
    "IMX571_HEIGHT",
    "IMX571_WIDTH",
    "MemoryBudgetReport",
    "estimate_memory_budget",
    "format_bytes",
    "image_bytes",
]
