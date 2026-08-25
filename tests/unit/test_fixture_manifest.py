from __future__ import annotations

from pathlib import Path

from ace_siril.fixture_manifest import load_manifest, materialize_fixture

MANIFEST = Path(__file__).parents[1] / "fixtures" / "manifest.json"


def test_synthetic_manifest_materializes_every_declared_fixture() -> None:
    specs = load_manifest(MANIFEST)

    assert {spec.name for spec in specs} == {"gradient_scene", "noisy_scene"}
    for spec in specs:
        image = materialize_fixture(spec)
        assert image.shape == spec.shape
        assert str(image.dtype) == spec.dtype
