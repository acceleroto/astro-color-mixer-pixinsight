from __future__ import annotations

import numpy as np
import pytest

from ace_siril.core.filters import (
    box_blur,
    gaussian_kernel,
    isotropic_gaussian_blur,
    smooth_step,
    soft_limit_signed,
)
from ace_siril.core.morphology import dilate, dilate_disk, disk_blur
from ace_siril.core.resampling import (
    downsample_average,
    downsample_max,
    downsample_rgb_antialias,
    max_edge_for_pixel_budget,
    upsample_bilinear,
)


def test_box_blur_uses_edge_replication_and_float64_accumulation() -> None:
    source = np.arange(9, dtype=np.float32).reshape(3, 3)

    result = box_blur(source, 1)

    expected = np.asarray(
        [
            [1.3333333, 2.0, 2.6666667],
            [3.3333333, 4.0, 4.6666665],
            [5.3333335, 6.0, 6.6666665],
        ],
        dtype=np.float32,
    )
    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-6)


def test_smooth_functions_support_array_bounds() -> None:
    values = np.asarray([[0.0, 0.5, 1.0]], dtype=np.float32)
    lower = values * 0.25
    upper = lower + 0.25

    result = smooth_step(lower, upper, values)

    assert result.shape == values.shape
    assert result[0, 0] == pytest.approx(0.0)
    assert result[0, 2] == pytest.approx(1.0)
    assert np.max(np.abs(soft_limit_signed(values, 0.1))) <= 0.100001


def test_gaussian_kernel_is_normalized_and_constant_preserving() -> None:
    kernel = gaussian_kernel(1.2)
    constant = np.full((8, 9), 0.37, dtype=np.float32)

    result = isotropic_gaussian_blur(constant, 1.2)

    assert float(np.sum(kernel)) == pytest.approx(1.0, abs=1e-6)
    np.testing.assert_allclose(result, constant, rtol=0, atol=1e-6)


def test_block_resampling_handles_partial_edges() -> None:
    source = np.arange(15, dtype=np.float32).reshape(3, 5)

    average, factor_a = downsample_average(source, 2)
    maximum, factor_m = downsample_max(source, 2)

    assert factor_a == factor_m == 2
    np.testing.assert_allclose(average, [[3.0, 5.0, 6.5], [10.5, 12.5, 14.0]])
    np.testing.assert_array_equal(maximum, [[6, 8, 9], [11, 13, 14]])


def test_endpoint_aligned_bilinear_interpolation() -> None:
    source = np.asarray([[0.0, 1.0], [2.0, 3.0]], dtype=np.float32)

    result = upsample_bilinear(source, 3, 3)

    np.testing.assert_allclose(result, [[0, 0.5, 1], [1, 1.5, 2], [2, 2.5, 3]])


def test_rgb_preview_downsample_matches_four_by_four_reference() -> None:
    source = np.arange(7 * 11 * 3, dtype=np.float32).reshape(7, 11, 3) / 300.0
    result, scale = downsample_rgb_antialias(source, 5)
    height, width, _ = source.shape
    target_height, target_width, _ = result.shape
    inverse = 1.0 / scale
    expected = np.empty_like(result)
    fractions = (np.arange(4, dtype=np.float32) + 0.5) / 4

    for y in range(target_height):
        source_y0 = y * inverse
        source_y1 = min(height, (y + 1) * inverse)
        sample_y = np.clip(
            np.floor(source_y0 + (source_y1 - source_y0) * fractions),
            0,
            height - 1,
        ).astype(np.intp)
        for x in range(target_width):
            source_x0 = x * inverse
            source_x1 = min(width, (x + 1) * inverse)
            sample_x = np.clip(
                np.floor(source_x0 + (source_x1 - source_x0) * fractions),
                0,
                width - 1,
            ).astype(np.intp)
            expected[y, x] = np.mean(source[np.ix_(sample_y, sample_x)], axis=(0, 1))

    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-6)


def test_morphology_preserves_impulse_and_uses_disk_shape() -> None:
    source = np.zeros((7, 7), dtype=np.float32)
    source[3, 3] = 1.0

    square = dilate(source, 2)
    disk = dilate_disk(source, 2)
    blurred = disk_blur(source, 2)

    assert square[1:6, 1:6].min() == 1.0
    assert disk[3, 1] == 1.0
    assert disk[1, 1] == 0.0
    assert float(np.sum(blurred)) == pytest.approx(1.0, abs=1e-6)


def test_pixel_budget_is_conservative() -> None:
    edge = max_edge_for_pixel_budget(5712, 3840, 4_000_000)

    assert edge < 5712
    assert edge >= 1
