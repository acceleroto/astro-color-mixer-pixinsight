from __future__ import annotations

import numpy as np
import pytest

from ace_siril.validation import compare_images, validate_output


def test_validation_metrics_are_zero_for_identical_images() -> None:
    image = np.full((4, 5, 3), 0.25, dtype=np.float32)

    report = compare_images(image, image.copy())

    assert report.mae == 0
    assert report.rmse == 0
    assert report.max_abs == 0
    assert report.ssim == pytest.approx(1.0)
    assert report.sample_count == image.size


def test_validation_metrics_support_spatial_masks() -> None:
    expected = np.zeros((3, 4, 3), dtype=np.float32)
    actual = expected.copy()
    actual[1, 2] = 0.1
    mask = np.zeros((3, 4), dtype=bool)
    mask[1, 2] = True

    report = compare_images(actual, expected, mask=mask)

    assert report.mae == pytest.approx(0.1)
    assert report.sample_count == 3


def test_validate_output_reports_shape_range_and_finite_errors() -> None:
    image = np.asarray([[[np.nan, 0.0, 2.0]]], dtype=np.float32)

    errors = validate_output(image, expected_shape=(2, 2, 3))

    assert any("shape mismatch" in error for error in errors)
    assert any("non-finite" in error for error in errors)
