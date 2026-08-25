from __future__ import annotations

from dataclasses import replace

from ace_siril.models import (
    AdvancedParameters,
    EffectParameters,
    LassoGeometry,
    LassoPoint,
    LocalPass,
    ProcessingRecipe,
    ProtectionParameters,
)
from ace_siril.ui.state import EditorState


def _large_lasso() -> LassoGeometry:
    return LassoGeometry(
        points=(
            LassoPoint(10, 10),
            LassoPoint(80, 10),
            LassoPoint(80, 80),
            LassoPoint(10, 80),
        ),
        feather=24,
    )


def test_pending_local_edit_is_previewable_without_being_committed() -> None:
    state = EditorState(params=EffectParameters(texture=12))
    state.begin_local_edit()
    state.set_lasso_points(_large_lasso().points)
    state.set_visible_params(replace(state.visible_params, clarity=35))

    preview_recipe = state.recipe()
    saved_recipe = state.recipe(include_pending=False)

    assert preview_recipe.params.texture == 12
    assert len(preview_recipe.local_passes) == 1
    assert preview_recipe.local_passes[0].params.clarity == 35
    assert saved_recipe.local_passes == ()
    assert state.local_passes == []


def test_commit_and_delete_preserve_ordered_local_recipe() -> None:
    state = EditorState()
    state.begin_local_edit()
    state.set_lasso_points(_large_lasso().points)
    state.set_visible_params(replace(state.visible_params, texture=20))
    assert state.commit_local_edit()

    state.begin_local_edit()
    state.set_lasso_points(
        tuple(
            LassoPoint(point.x + 100, point.y + 100) for point in _large_lasso().points
        )
    )
    state.set_visible_params(replace(state.visible_params, dehaze=-18))
    assert state.commit_local_edit()

    assert [local.params.texture for local in state.local_passes] == [20, 0]
    assert [local.params.dehaze for local in state.local_passes] == [0, -18]
    assert state.delete_local_pass(0)
    assert len(state.local_passes) == 1
    assert state.local_passes[0].params.dehaze == -18


def test_loaded_recipe_restores_advanced_protection_and_passes() -> None:
    local = LocalPass(
        params=EffectParameters(texture=22),
        advanced=AdvancedParameters(texture_scale=125),
        protection=ProtectionParameters(input_type="stars", protect_halos=False),
        lasso=_large_lasso(),
    )
    recipe = ProcessingRecipe(
        params=EffectParameters(dehaze=-31),
        advanced=AdvancedParameters(clarity_response="strong"),
        protection=ProtectionParameters(input_type="stars", protect_sky=False),
        local_passes=(local,),
    )
    state = EditorState()
    state.load_recipe(recipe)

    assert state.recipe(include_pending=False) == recipe
    assert not state.editing_local
