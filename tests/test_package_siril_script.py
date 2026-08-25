from __future__ import annotations

import os
import subprocess
import sys
from zipfile import ZipFile

from tools.check_siril_package import validate_package
from tools.package_siril_script import (
    build_siril_package,
    expected_archive_members,
    package_version_label,
)


def test_siril_package_has_the_exact_user_facing_layout(tmp_path) -> None:
    archive, checksum = build_siril_package(
        tmp_path / f"ACE-for-Siril-{package_version_label()}.zip"
    )

    assert validate_package(archive, checksum_path=checksum) == []
    with ZipFile(archive) as package:
        names = package.namelist()

    assert names == list(expected_archive_members())
    assert "Acceleroto/ACE for Siril.py" in names
    assert "Acceleroto/ace_siril/__init__.py" in names
    assert "Acceleroto/LICENSE.md" in names
    assert "Acceleroto/ATTRIBUTION.md" in names
    assert all(not name.startswith("src/") for name in names)
    assert all(not name.startswith("Acceleroto/updates/") for name in names)
    assert all(not name.endswith(".zip") for name in names)


def test_siril_package_build_is_byte_deterministic(tmp_path) -> None:
    first, first_checksum = build_siril_package(tmp_path / "first.zip")
    second, second_checksum = build_siril_package(tmp_path / "second.zip")

    assert first.read_bytes() == second.read_bytes()
    assert validate_package(first, checksum_path=first_checksum) == []
    assert validate_package(second, checksum_path=second_checksum) == []


def test_extracted_launcher_bootstraps_siril_dependencies(tmp_path) -> None:
    archive, _ = build_siril_package(tmp_path / "package.zip")
    install_root = tmp_path / "scripts"
    with ZipFile(archive) as package:
        package.extractall(install_root)

    marker = tmp_path / "ensure-installed.txt"
    (tmp_path / "sirilpy.py").write_text(
        """
from pathlib import Path
import os


def ensure_installed(name):
    with Path(os.environ["ACE_TEST_MARKER"]).open("a", encoding="utf-8") as stream:
        stream.write(name + "\\n")


def check_module_version(requirement):
    return requirement == ">=1.0.25"


class SirilInterface:
    def connect(self):
        raise RuntimeError("test connection stop")
""",
        encoding="utf-8",
    )
    environment = os.environ.copy()
    environment["ACE_TEST_MARKER"] = str(marker)
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, (str(tmp_path), environment.get("PYTHONPATH")))
    )
    launcher = install_root / "Acceleroto" / "ACE for Siril.py"
    result = subprocess.run(
        [sys.executable, str(launcher)],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )

    assert result.returncode != 0
    assert marker.read_text(encoding="utf-8").splitlines() == [
        "scipy",
        "PyQt6",
        "Pillow",
    ]
    assert "unable to connect the Siril Python interface" in result.stderr
