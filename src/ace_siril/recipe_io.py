"""Atomic recipe persistence with explicit schema/reference checks."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from .models import ACE_REFERENCE_VERSION, ProcessingRecipe


class RecipeFormatError(ValueError):
    """Raised when a persisted recipe cannot be safely loaded."""


def save_recipe(recipe: ProcessingRecipe, path: str | os.PathLike[str]) -> Path:
    """Write a deterministic UTF-8 recipe atomically."""

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(recipe.to_json())
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return destination


def load_recipe(
    path: str | os.PathLike[str], *, expected_reference: str = ACE_REFERENCE_VERSION
) -> ProcessingRecipe:
    """Load a recipe and reject incompatible schema or algorithm versions."""

    try:
        recipe = ProcessingRecipe.from_json(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise RecipeFormatError(f"invalid ACE recipe: {error}") from error
    if recipe.algorithm_version != expected_reference:
        raise RecipeFormatError(
            "recipe reference version "
            f"{recipe.algorithm_version!r} does not match {expected_reference!r}"
        )
    for local in recipe.local_passes:
        if local.algorithm_version != expected_reference:
            raise RecipeFormatError(
                "local pass reference version "
                f"{local.algorithm_version!r} does not match {expected_reference!r}"
            )
    return recipe


__all__ = ["RecipeFormatError", "load_recipe", "save_recipe"]
