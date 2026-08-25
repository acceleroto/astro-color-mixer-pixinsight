#!/usr/bin/env python3
"""Verify the pinned ACE 0.9.600 reference package."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from zipfile import BadZipFile, ZipFile

EXPECTED_SHA1 = "5c188b2f10d9812e4cac1f1f0602e950bf11e8ba"
EXPECTED_SHA256 = "25f7dbff62ee9f2b37ce9e9fd5567d86302fdcf0ee43a8e460fee49d0fc7b57e"
EXPECTED_MEMBERS = frozenset(
    {
        "src/scripts/CosgrovesCosmos/AstroContrastEnhancer/AstroContrastEnhancer.js",
        "LICENSE.md",
        "PORTING.md",
    }
)
DEFAULT_PACKAGE = (
    Path(__file__).resolve().parents[1]
    / "updates"
    / "AstroContrastEnhancer-0.9.600.zip"
)


def digest(path: Path, algorithm: str) -> str:
    hasher = hashlib.new(algorithm)
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify(path: Path) -> list[str]:
    errors: list[str] = []
    if not path.is_file():
        return [f"reference package not found: {path}"]

    actual_sha1 = digest(path, "sha1")
    actual_sha256 = digest(path, "sha256")
    if actual_sha1 != EXPECTED_SHA1:
        errors.append(f"SHA-1 mismatch: expected {EXPECTED_SHA1}, got {actual_sha1}")
    if actual_sha256 != EXPECTED_SHA256:
        errors.append(
            f"SHA-256 mismatch: expected {EXPECTED_SHA256}, got {actual_sha256}"
        )

    try:
        with ZipFile(path) as archive:
            members = frozenset(archive.namelist())
    except (BadZipFile, OSError) as error:
        errors.append(f"invalid reference ZIP: {error}")
    else:
        missing_members = sorted(EXPECTED_MEMBERS - members)
        if missing_members:
            errors.append(
                "reference ZIP is missing required members: "
                + ", ".join(missing_members)
            )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", nargs="?", type=Path, default=DEFAULT_PACKAGE)
    args = parser.parse_args()

    package = args.package.resolve()
    errors = verify(package)
    if errors:
        for error in errors:
            print(error)
        return 1

    print(f"verified ACE 0.9.600 reference: {package}")
    print(f"SHA-1:   {EXPECTED_SHA1}")
    print(f"SHA-256: {EXPECTED_SHA256}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
