from __future__ import annotations

import numpy as np

from ace_siril.core.color import luminance_from_rgb, saturation_from_rgb
from ace_siril.core.filters import soft_limit_signed, texture_scale_blur
from ace_siril.core.texture import (
    TEXTURE_BANDPASS_SOFT_LIMIT,
    build_texture_layers,
    texture_layer_for_mode,
)
from ace_siril.models import (
    TEXTURE_MODE_DEFAULT,
    TEXTURE_MODE_PRODUCT_MAP_STARS,
    TEXTURE_MODE_RAW_DOG,
    TEXTURE_MODES,
    AdvancedParameters,
)
from tests.fixtures.synthetic import noisy_scene


def test_default_texture_layer_matches_documented_source_formula() -> None:
    rgb = noisy_scene(20, 24)
    luminance = luminance_from_rgb(rgb)
    saturation = saturation_from_rgb(rgb)
    layers = build_texture_layers(
        luminance, saturation, AdvancedParameters(), mode=TEXTURE_MODE_DEFAULT
    )
    fine = texture_scale_blur(luminance, 1)
    band = texture_scale_blur(luminance, 3)
    raw = (luminance - fine) * 2.40 + (fine - band) * 1.34 * 0.26
    expected = soft_limit_signed(raw, TEXTURE_BANDPASS_SOFT_LIMIT)

    np.testing.assert_allclose(layers.primary, expected, rtol=0, atol=1e-6)


def test_texture_mode_routing_is_finite_and_shape_preserving() -> None:
    rgb = noisy_scene(18, 22)
    luminance = luminance_from_rgb(rgb)
    saturation = saturation_from_rgb(rgb)
    layers = build_texture_layers(
        luminance, saturation, AdvancedParameters(), mode=TEXTURE_MODE_DEFAULT
    )

    for mode in (
        TEXTURE_MODE_DEFAULT,
        TEXTURE_MODE_RAW_DOG,
        TEXTURE_MODE_PRODUCT_MAP_STARS,
    ):
        output = texture_layer_for_mode(layers, mode, 75)
        assert output.shape == luminance.shape
        assert np.isfinite(output).all()
        assert np.max(np.abs(output)) <= TEXTURE_BANDPASS_SOFT_LIMIT + 1e-6


def test_selected_texture_build_matches_full_mode_routing() -> None:
    rgb = noisy_scene(12, 14)
    luminance = luminance_from_rgb(rgb)
    saturation = saturation_from_rgb(rgb)

    for mode in sorted(TEXTURE_MODES):
        full = build_texture_layers(
            luminance,
            saturation,
            AdvancedParameters(),
            mode=mode,
        )
        selected = build_texture_layers(
            luminance,
            saturation,
            AdvancedParameters(),
            mode=mode,
            selected_only=True,
        )
        np.testing.assert_allclose(selected.primary, full.primary, rtol=0, atol=1e-6)
        np.testing.assert_allclose(
            selected.confidence, full.confidence, rtol=0, atol=1e-6
        )
        np.testing.assert_allclose(
            texture_layer_for_mode(selected, mode, 75),
            texture_layer_for_mode(full, mode, 75),
            rtol=0,
            atol=1e-6,
        )
