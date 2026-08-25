"""Launch the ACE Siril port from Siril's Python script runner.

This wrapper intentionally uses Siril's managed Python environment. It does
not import ``sirilpy`` successfully when run from an ordinary terminal.
"""

from __future__ import annotations

import sys
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent


def main() -> int:
    """Install runtime dependencies through Siril and launch ACE."""

    if not (SOURCE_ROOT / "ace_siril").is_dir():
        raise RuntimeError(f"ACE package directory does not exist: {SOURCE_ROOT}")

    try:
        import sirilpy as siril
    except ImportError as error:
        raise RuntimeError(
            "Run this file from Siril's Python script interface; "
            "sirilpy is supplied by Siril."
        ) from error

    for package in ("scipy", "PyQt6", "Pillow"):
        siril.ensure_installed(package)

    sys.path.insert(0, str(SOURCE_ROOT))
    from ace_siril.launcher import main as launch_ace

    return launch_ace()


if __name__ == "__main__":
    raise SystemExit(main())
