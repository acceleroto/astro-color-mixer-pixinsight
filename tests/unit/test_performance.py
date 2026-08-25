from __future__ import annotations

from ace_siril.performance import (
    IMX571_HEIGHT,
    IMX571_WIDTH,
    estimate_memory_budget,
    format_bytes,
    image_bytes,
)


def test_imx571_projection_is_explicitly_budgeted() -> None:
    report = estimate_memory_budget(IMX571_WIDTH, IMX571_HEIGHT)

    assert report.source_bytes == image_bytes(IMX571_WIDTH, IMX571_HEIGHT, 3)
    assert report.estimated_peak_bytes > report.source_bytes
    assert report.within_budget is False
    assert "GiB" in format_bytes(report.estimated_peak_bytes)
