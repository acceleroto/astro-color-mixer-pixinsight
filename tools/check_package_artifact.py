"""Check that the built wheel contains the public package and launcher."""

from __future__ import annotations

import zipfile
from pathlib import Path


def main() -> int:
    dist = Path(__file__).resolve().parents[1] / "dist"
    wheels = sorted(dist.glob("*.whl"))
    if len(wheels) != 1:
        raise SystemExit(f"expected exactly one wheel in {dist}, found {len(wheels)}")
    wheel = wheels[0]
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        required = {
            "ace_siril/__init__.py",
            "ace_siril/launcher.py",
            "ace_siril/core/engine.py",
            "ace_siril/validation.py",
        }
        missing = sorted(required - names)
        if missing:
            raise SystemExit(f"wheel is missing package members: {missing}")
        entry_points = [
            name for name in names if name.endswith(".dist-info/entry_points.txt")
        ]
        if len(entry_points) != 1:
            raise SystemExit("wheel does not contain one entry_points.txt")
        text = archive.read(entry_points[0]).decode("utf-8")
        if "ace-siril = ace_siril.launcher:main" not in text:
            raise SystemExit("wheel is missing the ace-siril launcher entry point")
    print(f"checked package artifact: {wheel.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
