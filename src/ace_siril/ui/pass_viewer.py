"""Pass list used to inspect and edit the ordered ACE recipe."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QWidget,
)

from ..models import LocalPass
from .controls import SectionPanel


def _effect_summary(local: LocalPass) -> str:
    values = (
        ("T", local.params.texture),
        ("C", local.params.clarity),
        ("D", local.params.dehaze),
    )
    return " ".join(f"{name}{value:+d}" for name, value in values if value)


class PassViewer(SectionPanel):
    """Display Global and ordered local passes with safe delete actions."""

    pass_selected = pyqtSignal(int)
    delete_requested = pyqtSignal(int)
    clear_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Pass Viewer", parent)
        self._committed_count = 0
        self._has_pending = False
        self.count_label = QLabel("Global | 0 locals", self.body)
        self.count_label.setProperty("role", "muted")
        self.list_widget = QListWidget(self.body)
        self.list_widget.setFixedHeight(150)
        self.list_widget.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.list_widget.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list_widget.setToolTip(
            "Global settings are followed by local passes in replay order"
        )
        self.delete_button = QPushButton("Delete local", self.body)
        self.clear_button = QPushButton("Clear locals", self.body)
        self.delete_button.setEnabled(False)
        self.clear_button.setEnabled(False)
        button_row = QHBoxLayout()
        button_row.setContentsMargins(0, 0, 0, 0)
        button_row.addWidget(self.delete_button)
        button_row.addWidget(self.clear_button)

        self.body_layout.addWidget(self.count_label)
        self.body_layout.addWidget(self.list_widget)
        self.body_layout.addLayout(button_row)
        self.list_widget.currentRowChanged.connect(self._row_changed)
        self.delete_button.clicked.connect(self._delete_current)
        self.clear_button.clicked.connect(self.clear_requested)
        self.set_passes(())

    def set_passes(
        self,
        passes: tuple[LocalPass, ...] | list[LocalPass],
        *,
        pending: bool = False,
        selected_local: int | None = None,
    ) -> None:
        self.list_widget.blockSignals(True)
        try:
            self.list_widget.clear()
            self._committed_count = len(passes)
            self._has_pending = pending
            global_item = QListWidgetItem("Global adjustment")
            global_item.setToolTip("The full-image adjustment")
            self.list_widget.addItem(global_item)
            for index, local in enumerate(passes, start=1):
                summary = _effect_summary(local) or "neutral"
                item = QListWidgetItem(
                    f"Local {index} • {summary} • {local.lasso.feather:.0f}px"
                )
                item.setToolTip(
                    f"Local pass {index}; {len(local.lasso.points)} lasso points"
                )
                self.list_widget.addItem(item)
            if pending:
                item = QListWidgetItem("Pending local edit  •  not committed")
                item.setToolTip("Commit the local edit to add it to the recipe")
                self.list_widget.addItem(item)
            row = (
                1 + selected_local
                if selected_local is not None and selected_local >= 0
                else 0
            )
            self.list_widget.setCurrentRow(min(row, self.list_widget.count() - 1))
        finally:
            self.list_widget.blockSignals(False)
        self._update_buttons()

    def _row_changed(self, row: int) -> None:
        self._update_buttons()
        self.pass_selected.emit(row - 1 if row > 0 else -1)

    def _update_buttons(self) -> None:
        row = self.list_widget.currentRow()
        self.delete_button.setEnabled(1 <= row <= self._committed_count)
        self.clear_button.setEnabled(self._committed_count > 0)
        pending_text = "  •  pending" if self._has_pending else ""
        self.count_label.setText(
            f"Global | {self._committed_count} locals{pending_text}"
        )

    def _delete_current(self) -> None:
        row = self.list_widget.currentRow()
        if 1 <= row <= self._committed_count:
            self.delete_requested.emit(row - 1)


__all__ = ["PassViewer"]
