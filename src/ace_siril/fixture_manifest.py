"""Executable deterministic synthetic-fixture manifest support."""

from __future__ import annotations

import importlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class FixtureSpec:
    name: str
    generator: str
    shape: tuple[int, ...]
    dtype: str
    minimum: float
    maximum: float


def load_manifest(path: str | Path) -> tuple[FixtureSpec, ...]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping) or int(raw.get("schema_version", -1)) != 1:
        raise ValueError("unsupported fixture manifest schema")
    fixtures = raw.get("fixtures", [])
    if not isinstance(fixtures, list):
        raise ValueError("fixture manifest fixtures must be a list")
    output: list[FixtureSpec] = []
    for item in fixtures:
        if not isinstance(item, Mapping):
            raise ValueError("fixture entries must be objects")
        value_range = item.get("range", [0.0, 1.0])
        if not isinstance(value_range, list) or len(value_range) != 2:
            raise ValueError("fixture range must have two values")
        output.append(
            FixtureSpec(
                name=str(item["name"]),
                generator=str(item["generator"]),
                shape=tuple(int(value) for value in item["shape"]),
                dtype=str(item["dtype"]),
                minimum=float(value_range[0]),
                maximum=float(value_range[1]),
            )
        )
    return tuple(output)


def materialize_fixture(spec: FixtureSpec) -> np.ndarray:
    module_name, separator, function_name = spec.generator.partition(":")
    if not separator:
        raise ValueError(
            f"fixture generator must use module:function: {spec.generator}"
        )
    module = importlib.import_module(module_name)
    generator = getattr(module, function_name, None)
    if not callable(generator):
        raise ValueError(f"fixture generator is not callable: {spec.generator}")
    array = np.asarray(generator(), dtype=np.dtype(spec.dtype))
    if array.shape != spec.shape:
        raise ValueError(
            f"fixture {spec.name} has shape {array.shape}, expected {spec.shape}"
        )
    if not np.isfinite(array).all():
        raise ValueError(f"fixture {spec.name} contains non-finite values")
    if np.min(array) < spec.minimum or np.max(array) > spec.maximum:
        raise ValueError(f"fixture {spec.name} exceeds its declared range")
    return np.array(array, copy=True, order="C")


__all__ = ["FixtureSpec", "load_manifest", "materialize_fixture"]
