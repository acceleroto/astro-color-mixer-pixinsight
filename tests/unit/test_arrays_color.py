from __future__ import annotations

import numpy as np
import pytest

from ace_siril.core.arrays import canonical_map, canonical_rgb, validate_rgb
from ace_siril.core.color import (
    MAX_RECONSTRUCTION_RATIO,
    MIN_RECONSTRUCTION_RATIO,
    apply_luminance_delta,
    luminance_from_rgb,
    recombine_luminance,
)
from tests.fixtures.synthetic import gradient_scene


def test_validate_rgb_copies_and_canonicalizes() -> None:
    source = gradient_scene()
    view = source[:, :, :]

    result = validate_rgb(view)

    assert result.dtype == np.float32
    assert result.shape == source.shape
    assert result.flags.owndata
    result[0, 0, 0] = 0.0
    assert source[0, 0, 0] != result[0, 0, 0] or source[0, 0, 0] == 0.0


def test_canonical_rgb_converts_chw_channel_order_and_origin() -> None:
    source = gradient_scene(4, 5)
    chw_bgr_bottom = np.moveaxis(source[::-1, :, ::-1], -1, 0)

    result = canonical_rgb(
        chw_bgr_bottom,
        layout="CHW",
        channel_order="BGR",
        origin="bottom-left",
    )

    np.testing.assert_allclose(result, source, rtol=0, atol=0)


def test_canonical_rgb_normalizes_uint16_host_data() -> None:
    raw = np.asarray([[[0, 32768, 65535]]], dtype=np.uint16)

    result = canonical_rgb(raw)

    assert result.dtype == np.float32
    np.testing.assert_allclose(result[0, 0], [0.0, 32768 / 65535, 1.0])


def test_canonical_rgb_can_rescale_explicitly_approved_float_data() -> None:
    raw = np.asarray([[[-1.0, 1.0, 3.0]]], dtype=np.float32)

    result = canonical_rgb(raw, float_normalization="rescale")

    np.testing.assert_allclose(result[0, 0], [0.0, 0.5, 1.0])
    np.testing.assert_array_equal(raw, [[[-1.0, 1.0, 3.0]]])


def test_invalid_array_contracts_are_rejected() -> None:
    with pytest.raises(ValueError, match="shape"):
        validate_rgb(np.zeros((4, 5), dtype=np.float32))
    with pytest.raises(ValueError, match="normalized"):
        validate_rgb(np.full((4, 5, 3), 1.1, dtype=np.float32))
    with pytest.raises(ValueError, match="scalar map"):
        canonical_map(np.zeros((2, 2)), height=2, width=3)


def test_luminance_coefficients_and_reconstruction_ratio_limits() -> None:
    rgb = np.asarray([[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]], dtype=np.float32)

    luminance = luminance_from_rgb(rgb)
    assert luminance[0, 0] == pytest.approx(0.2126, abs=1e-6)
    assert luminance[0, 1] == pytest.approx(0.7152, abs=1e-6)

    target = np.asarray([[1.0, 0.0]], dtype=np.float32)
    result = recombine_luminance(rgb, target, source_luminance=luminance)
    ratio = result[0, 0, 0] / rgb[0, 0, 0]
    assert MIN_RECONSTRUCTION_RATIO <= ratio <= MAX_RECONSTRUCTION_RATIO
    assert np.isfinite(result).all()


def test_exact_zero_delta_preserves_source_values() -> None:
    source = gradient_scene()
    result = apply_luminance_delta(source, np.zeros(source.shape[:2], dtype=np.float32))

    np.testing.assert_array_equal(result, source)
