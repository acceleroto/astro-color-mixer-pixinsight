from __future__ import annotations

from pathlib import Path

import pytest

from ace_siril.models import EffectParameters, ProcessingRecipe
from ace_siril.recipe_io import RecipeFormatError, load_recipe, save_recipe


def test_recipe_save_is_deterministic_and_round_trips(tmp_path: Path) -> None:
    recipe = ProcessingRecipe(params=EffectParameters(texture=30))
    path = tmp_path / "recipe.json"

    save_recipe(recipe, path)
    first = path.read_bytes()
    save_recipe(recipe, path)

    assert path.read_bytes() == first
    assert load_recipe(path) == recipe


def test_recipe_load_rejects_unknown_reference_version(tmp_path: Path) -> None:
    path = tmp_path / "future.json"
    path.write_text(
        '{"algorithm_version":"99.0.0","schema_version":1,'
        '"params":{},"advanced":{},"protection":{},"local_passes":[]}',
        encoding="utf-8",
    )

    with pytest.raises(RecipeFormatError, match="reference version"):
        load_recipe(path)
