from __future__ import annotations

import numpy as np

from ace_siril.core.color import luminance_from_rgb
from ace_siril.core.dehaze import (
    apply_negative_haze,
    build_veil_fields,
    compute_dehaze_delta,
    dehaze_strength,
)
from ace_siril.core.filters import local_floor
from ace_siril.models import AdvancedParameters
from tests.fixtures.synthetic import gradient_scene


def test_veil_fields_and_positive_dehaze_are_finite() -> None:
    rgb = gradient_scene(24, 30)
    luminance = luminance_from_rgb(rgb)
    floor = local_floor(luminance, 8)
    fields = build_veil_fields(luminance, floor, AdvancedParameters())

    delta = compute_dehaze_delta(
        luminance,
        fields,
        65,
        AdvancedParameters(),
        background_allowed=np.ones_like(luminance),
    )

    assert dehaze_strength(65) > 0
    for field in (
        fields.veil,
        fields.confidence,
        fields.veil_excess,
        fields.compact_allowed,
        fields.highlight_allowed,
        delta,
    ):
        assert np.isfinite(field).all()
    assert np.min(fields.confidence) >= 0
    assert np.max(fields.confidence) <= 1


def test_negative_dehaze_adds_a_bounded_haze_and_chroma_veil() -> None:
    rgb = gradient_scene(16, 20)
    luminance = luminance_from_rgb(rgb)

    result = apply_negative_haze(rgb, luminance, -70, AdvancedParameters())

    assert np.isfinite(result).all()
    assert np.min(result) >= 0
    assert np.max(result) <= 1
    assert not np.array_equal(result, rgb)
