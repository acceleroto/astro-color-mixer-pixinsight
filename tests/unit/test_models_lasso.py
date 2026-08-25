from __future__ import annotations

import json

import numpy as np
import pytest

from ace_siril.core.lasso import (
    build_lasso_weight_map,
    distance_to_segment_squared,
    finalize_points,
    point_in_polygon,
)
from ace_siril.models import (
    EffectParameters,
    LassoGeometry,
    LassoPoint,
    LocalPass,
    ProcessingRecipe,
)


def square_geometry(*, feather: float = 0, inverted: bool = False) -> LassoGeometry:
    return LassoGeometry(
        points=(
            LassoPoint(2, 2),
            LassoPoint(14, 2),
            LassoPoint(14, 14),
            LassoPoint(2, 14),
        ),
        feather=feather,
        inverted=inverted,
    )


def test_lasso_uses_pixel_centers_and_even_odd_inclusion() -> None:
    geometry = square_geometry()
    weights = build_lasso_weight_map(18, 18, geometry)

    assert point_in_polygon(3.5, 3.5, geometry.points)
    assert not point_in_polygon(1.5, 1.5, geometry.points)
    assert weights[3, 3] == pytest.approx(1.0)
    assert weights[1, 1] == pytest.approx(0.0)


def test_lasso_feather_and_inversion_are_bounded() -> None:
    feathered = build_lasso_weight_map(18, 18, square_geometry(feather=4))
    inverted = build_lasso_weight_map(18, 18, square_geometry(inverted=True))

    assert 0.0 < feathered[2, 2] < 1.0
    assert inverted[1, 1] == pytest.approx(1.0)
    assert inverted[3, 3] == pytest.approx(0.0)
    assert np.min(feathered) >= 0
    assert np.max(feathered) <= 1


def test_lasso_geometry_requires_area_and_local_pass_effect() -> None:
    with pytest.raises(ValueError, match="valid lasso"):
        LocalPass(
            params=EffectParameters(texture=10),
            lasso=LassoGeometry(
                points=(LassoPoint(0, 0), LassoPoint(1, 0), LassoPoint(0, 1))
            ),
        )
    local = LocalPass(params=EffectParameters(texture=10), lasso=square_geometry())
    recipe = ProcessingRecipe(
        params=EffectParameters(texture=4),
        local_passes=(local,),
    )

    restored = ProcessingRecipe.from_json(recipe.to_json())

    assert restored == recipe
    assert json.loads(restored.to_json())["schema_version"] == 1


def test_point_cleanup_and_segment_distance_are_deterministic() -> None:
    points = tuple(LassoPoint(float(i), float(i % 3)) for i in range(100))
    finalized = finalize_points(points)

    assert 3 <= len(finalized) <= 80
    assert distance_to_segment_squared(
        LassoPoint(2, 1), LassoPoint(0, 0), LassoPoint(4, 0)
    ) == pytest.approx(1.0)
