from __future__ import annotations

import numpy as np

from ace_siril.core.color import saturation_from_rgb
from ace_siril.core.protection import (
    build_background_protection,
    build_star_protection,
    build_texture_grid_guard,
)
from ace_siril.models import AdvancedParameters
from tests.fixtures.synthetic import gradient_scene


def test_star_protection_detects_compact_bright_sources_and_toggle() -> None:
    source = np.full((32, 32), 0.10, dtype=np.float32)
    source[16, 16] = 1.0

    protected = build_star_protection(
        source,
        AdvancedParameters(),
        protect_stars=True,
        protect_halos=True,
    )
    disabled = build_star_protection(
        source,
        AdvancedParameters(),
        protect_stars=False,
        protect_halos=False,
    )

    assert protected.protection_mask[16, 16] > protected.protection_mask[0, 0]
    assert protected.allowed_weight[16, 16] < 1.0
    assert np.all(disabled.allowed_weight == 1.0)


def test_background_protection_and_grid_guard_are_bounded() -> None:
    rgb = gradient_scene(24, 28)
    luminance = np.mean(rgb, axis=-1).astype(np.float32)
    structure = np.abs(luminance - np.roll(luminance, 1, axis=0))
    floor, confidence, allowed = build_background_protection(
        luminance, structure, AdvancedParameters()
    )
    risk, weight = build_texture_grid_guard(luminance, structure, 0.8)

    for field in (floor, confidence, allowed, risk, weight):
        assert field.shape == luminance.shape
        assert np.isfinite(field).all()
        assert np.min(field) >= 0
        assert np.max(field) <= 1


def test_saturation_input_is_compatible_with_starless_scene() -> None:
    rgb = gradient_scene(12, 16)

    saturation = saturation_from_rgb(rgb)

    assert saturation.shape == rgb.shape[:2]
    assert np.min(saturation) >= 0
    assert np.max(saturation) <= 1
