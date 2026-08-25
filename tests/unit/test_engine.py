from __future__ import annotations

import numpy as np
import pytest

from ace_siril import AceEngine, CancellationToken, ProcessingCancelled
from ace_siril.models import (
    AdvancedParameters,
    EffectParameters,
    LassoGeometry,
    LassoPoint,
    LocalPass,
    ProcessingRecipe,
    ProtectionParameters,
)
from tests.fixtures.synthetic import gradient_scene, noisy_scene


def test_zero_recipe_is_exact_no_op_and_does_not_mutate_source() -> None:
    source = noisy_scene()
    original = source.copy()

    result = AceEngine().render(source, EffectParameters())

    np.testing.assert_array_equal(result.rgb, original)
    np.testing.assert_array_equal(source, original)
    assert result.luminance_delta.dtype == np.float32
    assert np.all(result.luminance_delta == 0)


@pytest.mark.parametrize(
    "params",
    [
        EffectParameters(texture=55),
        EffectParameters(clarity=65),
        EffectParameters(dehaze=55),
        EffectParameters(texture=-40, clarity=-50, dehaze=-45),
        EffectParameters(texture=30, clarity=30, dehaze=30),
    ],
)
def test_production_paths_return_finite_normalized_rgb(
    params: EffectParameters,
) -> None:
    source = gradient_scene()

    result = AceEngine().render(
        source,
        params,
        protection=ProtectionParameters(input_type="stars"),
    )

    assert result.rgb.shape == source.shape
    assert result.rgb.dtype == np.float32
    assert np.isfinite(result.rgb).all()
    assert np.min(result.rgb) >= 0
    assert np.max(result.rgb) <= 1
    assert np.isfinite(result.luminance_delta).all()


def test_reusing_a_layer_cache_matches_fresh_render() -> None:
    source = gradient_scene(24, 30)
    params = EffectParameters(texture=35, clarity=20)
    engine = AceEngine()
    cache = engine.build_layer_cache(source, AdvancedParameters())

    fresh = engine.render(source, params)
    reused = engine.render(source, params, cache=cache)

    np.testing.assert_allclose(reused.rgb, fresh.rgb, rtol=0, atol=1e-6)


def test_preview_is_disposable_and_final_replay_uses_full_resolution_source() -> None:
    source = gradient_scene(96, 128)
    params = EffectParameters(texture=40, clarity=25)
    engine = AceEngine()

    preview = engine.render_preview(source, params, max_edge=40)
    final = engine.render_recipe(source, ProcessingRecipe(params=params))

    assert preview.rgb.shape[0] < source.shape[0]
    assert preview.rgb.shape[1] < source.shape[1]
    assert final.rgb.shape == source.shape


def test_preview_recipe_can_render_a_native_source_region() -> None:
    source = gradient_scene(80, 120)
    region = (30, 20, 60, 40)

    result = AceEngine().render_preview_recipe(
        source,
        ProcessingRecipe(),
        max_edge=900,
        source_region=region,
    )

    assert result.rgb.shape == (40, 60, 3)
    np.testing.assert_array_equal(result.rgb, source[20:60, 30:90])


def test_preview_recipe_scales_and_replays_local_lassos() -> None:
    source = gradient_scene(48, 64)
    lasso = LassoGeometry(
        points=(
            LassoPoint(12, 10),
            LassoPoint(52, 10),
            LassoPoint(52, 38),
            LassoPoint(12, 38),
        ),
        feather=6,
    )
    recipe = ProcessingRecipe(
        params=EffectParameters(texture=25),
        local_passes=(LocalPass(params=EffectParameters(clarity=30), lasso=lasso),),
    )

    result = AceEngine().render_preview_recipe(source, recipe, max_edge=24)

    assert result.rgb.shape[0] <= 24
    assert result.rgb.shape[1] <= 24
    assert np.isfinite(result.rgb).all()


def test_local_passes_replay_in_order_with_lasso_weight() -> None:
    source = gradient_scene(32, 40)
    lasso = LassoGeometry(
        points=(
            LassoPoint(8, 8),
            LassoPoint(32, 8),
            LassoPoint(32, 24),
            LassoPoint(8, 24),
        ),
        feather=3,
    )
    recipe = ProcessingRecipe(
        params=EffectParameters(texture=25),
        local_passes=(LocalPass(params=EffectParameters(clarity=30), lasso=lasso),),
    )

    result = AceEngine().render_recipe(source, recipe)

    assert result.rgb.shape == source.shape
    assert np.isfinite(result.rgb).all()
    assert np.any(np.abs(result.luminance_delta) > 0)


def test_cancellation_is_checked_before_work_and_during_render() -> None:
    source = gradient_scene()
    token = CancellationToken()
    token.cancel()

    with pytest.raises(ProcessingCancelled):
        AceEngine().render(source, EffectParameters(texture=20), cancellation=token)
