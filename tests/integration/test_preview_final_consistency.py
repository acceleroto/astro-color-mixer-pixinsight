from __future__ import annotations

import numpy as np

from ace_siril import AceEngine
from ace_siril.models import EffectParameters, ProcessingRecipe
from tests.fixtures.synthetic import gradient_scene


def test_final_replay_is_independent_of_preview_pixels() -> None:
    source = gradient_scene(48, 64)
    recipe = ProcessingRecipe(params=EffectParameters(texture=25, clarity=18))
    engine = AceEngine()

    preview = engine.render_preview(source, recipe.params, max_edge=24)
    final_from_source = engine.render_recipe(source, recipe)
    final_again = engine.render_recipe(source.copy(), recipe)

    assert preview.rgb.shape != source.shape
    assert final_from_source.rgb.shape == source.shape
    np.testing.assert_array_equal(final_from_source.rgb, final_again.rgb)
