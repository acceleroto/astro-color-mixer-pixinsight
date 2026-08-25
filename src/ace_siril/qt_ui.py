"""Compatibility entry points for the ACE for Siril Qt interface.

The implementation now lives in :mod:`ace_siril.ui`; this module keeps the
original import paths stable for Siril launchers and third-party callers.
"""

from __future__ import annotations

from typing import Any

from PyQt6.QtWidgets import QApplication

from .core.engine import CancellationToken
from .models import ProcessingRecipe, SourceSnapshot
from .siril_adapter import SirilAdapter
from .ui.controls import CenterTickSlider
from .ui.main_window import PREVIEW_TABS
from .ui.main_window import AceWindow as _AceWindow
from .ui.preview_canvas import PreviewCanvas
from .ui.theme import SIRIL_ACE_STYLE
from .workflow import apply_recipe

_SIRIL_DARK_STYLE = SIRIL_ACE_STYLE
_CenterTickSlider = CenterTickSlider
_PreviewCanvas = PreviewCanvas


class AceWindow(_AceWindow):
    """Backwards-compatible window whose Apply hook remains monkeypatchable."""

    def _run_apply(
        self,
        recipe: ProcessingRecipe,
        filename: str | None,
        close_after_apply: bool,
        token: CancellationToken,
    ) -> Any:
        return apply_recipe(
            self.adapter,
            self.source,
            recipe,
            filename=filename,
            apply_to_target=close_after_apply,
            cancellation=token,
            on_progress=lambda stage: self.apply_progress.emit(stage),
        )


def run_window(adapter: SirilAdapter, source: SourceSnapshot) -> int:
    """Show the compatibility window while respecting an existing QApplication."""

    application = QApplication.instance() or QApplication([])
    window = AceWindow(adapter, source)
    window.show()
    return application.exec()


__all__ = [
    "AceWindow",
    "PREVIEW_TABS",
    "SIRIL_ACE_STYLE",
    "_CenterTickSlider",
    "_PreviewCanvas",
    "_SIRIL_DARK_STYLE",
    "run_window",
]
