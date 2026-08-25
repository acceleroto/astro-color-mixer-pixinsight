"""Siril entry point for the ACE Qt application."""

from __future__ import annotations

from PyQt6.QtWidgets import QApplication, QMessageBox

from .qt_ui import run_window
from .siril_adapter import OutOfRangeHostImageError, SirilAdapter


def _confirm_float_rescale(error: OutOfRangeHostImageError) -> bool:
    """Ask before changing out-of-range host pixels in ACE's memory."""

    application = QApplication.instance()
    if application is None:
        application = QApplication([])
    result = QMessageBox.question(
        None,
        "Normalize image for Astro Contrast Enhancer",
        (
            "The active image contains floating-point values outside ACE's "
            "required [0, 1] range.\n\n"
            f"Observed range: {error.minimum:g} to {error.maximum:g}\n\n"
            "Rescale a private in-memory copy so ACE can process it? "
            "The active Siril image will not be modified. Extreme outliers "
            "may affect the rescaling."
        ),
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    )
    return result == QMessageBox.StandardButton.Yes


def main() -> int:
    """Connect to Siril, snapshot the active image, and open ACE."""

    adapter = SirilAdapter.connect()
    try:
        source = adapter.load_snapshot()
    except OutOfRangeHostImageError as error:
        if not _confirm_float_rescale(error):
            return 0
        source = adapter.load_snapshot(float_normalization="rescale")
    return run_window(adapter, source)


if __name__ == "__main__":
    raise SystemExit(main())
