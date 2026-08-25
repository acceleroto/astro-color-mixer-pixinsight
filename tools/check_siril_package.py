"""Validate a user-facing ACE for Siril ZIP package."""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from zipfile import ZIP_STORED, BadZipFile, ZipFile

try:
    from .package_siril_script import (
        LAUNCHER_NAME,
        LAUNCHER_SOURCE,
        PACKAGE_DIRECTORY,
        _read_payload,
        default_archive_path,
        default_checksum_path,
        expected_archive_members,
        package_version,
        package_version_label,
        project_metadata_version,
    )
except ImportError:
    from package_siril_script import (  # type: ignore[no-redef]
        LAUNCHER_NAME,
        LAUNCHER_SOURCE,
        PACKAGE_DIRECTORY,
        _read_payload,
        default_archive_path,
        default_checksum_path,
        expected_archive_members,
        package_version,
        package_version_label,
        project_metadata_version,
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _version_path() -> str:
    return f"{PACKAGE_DIRECTORY}/ace_siril/version.py"


def validate_package(
    archive_path: Path,
    *,
    checksum_path: Path | None = None,
) -> list[str]:
    """Return validation errors for a packaged Siril ZIP."""

    archive_path = Path(archive_path)
    errors: list[str] = []
    if not archive_path.is_file():
        return [f"package not found: {archive_path}"]

    try:
        with ZipFile(archive_path) as archive:
            names = archive.namelist()
            infos = archive.infolist()
            payloads = {name: archive.read(name) for name in set(names)}
            archive_comment = archive.comment
    except (BadZipFile, OSError) as error:
        return [f"invalid Siril package ZIP: {error}"]

    expected = set(expected_archive_members())
    actual = set(names)
    if len(names) != len(actual):
        errors.append("package contains duplicate ZIP member names")
    if names != sorted(names):
        errors.append("package members are not sorted")
    missing = sorted(expected - actual)
    if missing:
        errors.append("package is missing required members: " + ", ".join(missing))
    unexpected = sorted(actual - expected)
    if unexpected:
        errors.append("package contains unexpected members: " + ", ".join(unexpected))
    if archive_comment:
        errors.append("package contains an unexpected ZIP comment")
    if project_metadata_version() != package_version():
        errors.append("pyproject.toml and ace_siril.version disagree")

    for info in infos:
        if info.date_time != (1980, 1, 1, 0, 0, 0):
            errors.append(f"member has a non-deterministic timestamp: {info.filename}")
        if info.compress_type != ZIP_STORED:
            errors.append(f"member is not stored without compression: {info.filename}")
        if info.external_attr != 0o100644 << 16:
            errors.append(f"member has non-deterministic permissions: {info.filename}")

    launcher_name = f"{PACKAGE_DIRECTORY}/{LAUNCHER_NAME}"
    if launcher_name in payloads and LAUNCHER_SOURCE.is_file():
        if payloads[launcher_name] != _read_payload(LAUNCHER_SOURCE):
            errors.append("packaged launcher does not match the checkout launcher")

    version_name = _version_path()
    if version_name in payloads:
        version_text = payloads[version_name].decode("utf-8")
        if f'__version__ = "{package_version()}"' not in version_text:
            errors.append("packaged version does not match project metadata")
        if f'__version_label__ = "{package_version_label()}"' not in version_text:
            errors.append("packaged display version does not match project metadata")

    checksum = (
        Path(checksum_path)
        if checksum_path is not None
        else default_checksum_path(archive_path)
    )
    if not checksum.is_file():
        errors.append(f"checksum sidecar not found: {checksum}")
    else:
        expected_line = f"{_sha256(archive_path)}  {archive_path.name}"
        actual_line = checksum.read_text(encoding="utf-8").strip()
        if actual_line != expected_line:
            errors.append(
                f"SHA-256 sidecar mismatch: expected {expected_line}, got {actual_line}"
            )

    return errors


def main() -> int:
    """Validate a packaged Siril ZIP and its checksum sidecar."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "archive",
        nargs="?",
        type=Path,
        default=default_archive_path(),
    )
    parser.add_argument("--sha256", type=Path)
    args = parser.parse_args()

    errors = validate_package(args.archive, checksum_path=args.sha256)
    if errors:
        for error in errors:
            print(error)
        return 1
    print(f"validated Siril package: {args.archive}")
    print(f"SHA-256: {_sha256(args.archive)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
