"""Build a deterministic user-facing ACE for Siril ZIP package."""

from __future__ import annotations

import argparse
import ast
import hashlib
import re
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = PROJECT_ROOT / "src"
PACKAGE_ROOT = SOURCE_ROOT / "ace_siril"
VERSION_FILE = PACKAGE_ROOT / "version.py"
PYPROJECT_FILE = PROJECT_ROOT / "pyproject.toml"
LAUNCHER_SOURCE = SOURCE_ROOT / "run_ace_in_siril.py"
PACKAGE_DIRECTORY = "Acceleroto"
LAUNCHER_NAME = "ACE for Siril.py"

STATIC_FILES = (
    ("LICENSE.md", PROJECT_ROOT / "LICENSE.md"),
    ("ATTRIBUTION.md", PROJECT_ROOT / "ATTRIBUTION.md"),
    ("README.md", PROJECT_ROOT / "README.md"),
    ("CHANGELOG.md", PROJECT_ROOT / "CHANGELOG.md"),
    ("docs/siril-installation.md", PROJECT_ROOT / "docs" / "siril-installation.md"),
)
TEXT_SUFFIXES = frozenset({".md", ".py", ".txt"})


def _version_metadata() -> tuple[str, str]:
    """Read the release versions without importing runtime dependencies."""

    tree = ast.parse(VERSION_FILE.read_text(encoding="utf-8"))
    values: dict[str, str] = {}
    for statement in tree.body:
        if not isinstance(statement, ast.Assign):
            continue
        for target in statement.targets:
            if not isinstance(target, ast.Name):
                continue
            if target.id not in {"__version__", "__version_label__"}:
                continue
            value = ast.literal_eval(statement.value)
            if not isinstance(value, str):
                raise ValueError(f"{target.id} must be a string")
            values[target.id] = value
    try:
        return values["__version__"], values["__version_label__"]
    except KeyError as error:
        raise ValueError(f"missing version assignment: {error.args[0]}") from error


def package_version() -> str:
    """Return the normalized package version used by build metadata."""

    return _version_metadata()[0]


def project_metadata_version() -> str:
    """Return the version declared in pyproject.toml."""

    text = PYPROJECT_FILE.read_text(encoding="utf-8")
    match = re.search(r'(?m)^version\s*=\s*"([^"]+)"\s*$', text)
    if match is None:
        raise ValueError("pyproject.toml does not declare a project version")
    return match.group(1)


def package_version_label() -> str:
    """Return the human-readable release version."""

    return _version_metadata()[1]


def default_archive_path() -> Path:
    """Return the default local output path."""

    return PROJECT_ROOT / "dist" / f"ACE-for-Siril-{package_version_label()}.zip"


def default_checksum_path(archive: Path) -> Path:
    """Return the standard checksum sidecar path for an archive."""

    return archive.with_suffix(".sha256")


def _archive_sources() -> tuple[tuple[str, Path], ...]:
    """Return the explicit, sorted source allowlist for the Siril package."""

    entries: dict[str, Path] = {}
    entries[f"{PACKAGE_DIRECTORY}/{LAUNCHER_NAME}"] = LAUNCHER_SOURCE
    for archive_relative, source in STATIC_FILES:
        entries[f"{PACKAGE_DIRECTORY}/{archive_relative}"] = source
    for source in PACKAGE_ROOT.rglob("*.py"):
        if any(part.startswith(".") or part == "__pycache__" for part in source.parts):
            continue
        relative = source.relative_to(PACKAGE_ROOT).as_posix()
        entries[f"{PACKAGE_DIRECTORY}/ace_siril/{relative}"] = source
    return tuple(sorted(entries.items()))


def expected_archive_members() -> tuple[str, ...]:
    """Return the exact archive member list expected from this checkout."""

    return tuple(name for name, _ in _archive_sources())


def _read_payload(path: Path) -> bytes:
    """Read a release text file with normalized line endings."""

    if path.suffix.lower() not in TEXT_SUFFIXES:
        return path.read_bytes()
    text = path.read_text(encoding="utf-8")
    return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")


def _zip_info(name: str) -> ZipInfo:
    """Create a stable ZIP member descriptor."""

    info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = ZIP_STORED
    info.create_system = 3
    info.create_version = 20
    info.extract_version = 20
    info.external_attr = 0o100644 << 16
    info.extra = b""
    info.comment = b""
    info.internal_attr = 0
    return info


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_siril_package(
    output: Path,
    *,
    sha256_output: Path | None = None,
) -> tuple[Path, Path]:
    """Build the deterministic Siril ZIP and its SHA-256 sidecar."""

    output = Path(output)
    checksum = (
        Path(sha256_output)
        if sha256_output is not None
        else default_checksum_path(output)
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    checksum.parent.mkdir(parents=True, exist_ok=True)

    if project_metadata_version() != package_version():
        raise ValueError(
            "pyproject.toml and ace_siril.version disagree: "
            f"{project_metadata_version()} != {package_version()}"
        )

    sources = _archive_sources()
    missing = [str(source) for _, source in sources if not source.is_file()]
    if missing:
        raise FileNotFoundError("missing package sources: " + ", ".join(missing))

    with ZipFile(output, "w", compression=ZIP_STORED, allowZip64=True) as archive:
        for name, source in sources:
            archive.writestr(_zip_info(name), _read_payload(source))

    digest = _sha256(output)
    with checksum.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(f"{digest}  {output.name}\n")
    return output, checksum


def main() -> int:
    """Build the release package from the repository checkout."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=default_archive_path())
    parser.add_argument("--sha256-output", type=Path)
    args = parser.parse_args()

    archive, checksum = build_siril_package(
        args.output,
        sha256_output=args.sha256_output,
    )
    print(f"created Siril package: {archive}")
    print(f"created SHA-256 checksum: {checksum}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
