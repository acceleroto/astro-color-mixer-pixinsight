from __future__ import annotations

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from tools.verify_reference_package import EXPECTED_MEMBERS, verify

REFERENCE_PACKAGE = (
    Path(__file__).resolve().parents[1]
    / "updates"
    / "AstroContrastEnhancer-0.9.600.zip"
)


def test_pinned_reference_package_is_valid() -> None:
    assert verify(REFERENCE_PACKAGE) == []


def test_missing_reference_package_is_reported(tmp_path: Path) -> None:
    errors = verify(tmp_path / "missing.zip")

    assert errors == [f"reference package not found: {tmp_path / 'missing.zip'}"]


def test_tampered_reference_package_reports_hash_mismatch(tmp_path: Path) -> None:
    package = tmp_path / "tampered.zip"
    package.write_bytes(REFERENCE_PACKAGE.read_bytes() + b"tampered")

    errors = verify(package)

    assert any("SHA-1 mismatch" in error for error in errors)
    assert any("SHA-256 mismatch" in error for error in errors)


def test_invalid_zip_reports_archive_error(tmp_path: Path) -> None:
    package = tmp_path / "not-a-zip.zip"
    package.write_bytes(b"not a zip")

    errors = verify(package)

    assert any("invalid reference ZIP" in error for error in errors)


def test_structurally_incomplete_zip_reports_missing_members(tmp_path: Path) -> None:
    package = tmp_path / "incomplete.zip"
    with ZipFile(package, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(next(iter(EXPECTED_MEMBERS)), b"placeholder")

    errors = verify(package)

    assert any("missing required members" in error for error in errors)
