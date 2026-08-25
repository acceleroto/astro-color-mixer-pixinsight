"""Validate synthetic fixture manifests and print deterministic self-metrics."""

from __future__ import annotations

import argparse
from pathlib import Path

from ace_siril.fixture_manifest import load_manifest, materialize_fixture
from ace_siril.validation import compare_images

DEFAULT_MANIFEST = (
    Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "manifest.json"
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", nargs="?", type=Path, default=DEFAULT_MANIFEST)
    args = parser.parse_args()
    for spec in load_manifest(args.manifest.resolve()):
        fixture = materialize_fixture(spec)
        report = compare_images(fixture, fixture.copy())
        print(f"{spec.name}: {report.to_json()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
