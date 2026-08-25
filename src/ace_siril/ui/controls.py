"""Reusable controls for the ACE for Siril parameter panels."""

from __future__ import annotations

from typing import Any

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStyle,
    QStyleOptionSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..models import AdvancedParameters
from .theme import ACE_GOLD, ACE_GOLD_BRIGHT


class CenterTickSlider(QSlider):
    """Horizontal slider with an always-visible zero-position marker."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(28)

    def paintEvent(self, event: Any) -> None:
        super().paintEvent(event)
        if self.orientation() != Qt.Orientation.Horizontal:
            return
        if not self.minimum() <= 0 <= self.maximum():
            return

        option = QStyleOptionSlider()
        self.initStyleOption(option)
        style = self.style()
        if style is None:
            return
        groove = style.subControlRect(
            QStyle.ComplexControl.CC_Slider,
            option,
            QStyle.SubControl.SC_SliderGroove,
            self,
        )
        slider_length = style.pixelMetric(
            QStyle.PixelMetric.PM_SliderLength, option, self
        )
        available = style.pixelMetric(
            QStyle.PixelMetric.PM_SliderSpaceAvailable, option, self
        )
        position = QStyle.sliderPositionFromValue(
            self.minimum(),
            self.maximum(),
            0,
            available,
            option.upsideDown,
        )
        x = slider_length // 2 + position
        start_y = max(groove.bottom() + 2, self.height() - 10)
        end_y = self.height() - 2
        painter = QPainter(self)
        painter.setPen(QPen(QColor(ACE_GOLD_BRIGHT), 2))
        painter.drawLine(x, start_y, x, end_y)
        painter.end()


class SectionPanel(QFrame):
    """A compact titled panel matching the dense upstream control layout."""

    def __init__(
        self,
        title: str,
        parent: QWidget | None = None,
        *,
        role: str = "panel",
    ) -> None:
        super().__init__(parent)
        self.setProperty("role", role)
        self.title_label = QLabel(title, self)
        self.title_label.setProperty("role", "section-title")
        self.title_label.setContentsMargins(2, 0, 0, 0)
        self.body = QWidget(self)
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(2, 0, 2, 2)
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(7, 6, 7, 6)
        panel_layout.setSpacing(4)
        panel_layout.addWidget(self.title_label)
        panel_layout.addWidget(self.body)


class ParameterControl(QWidget):
    """A labeled, bipolar slider with endpoint guides and reset affordance."""

    valueChanged = pyqtSignal(int)

    def __init__(
        self,
        title: str,
        minimum: int,
        maximum: int,
        value: int = 0,
        *,
        helper: str = "",
        accent: str = ACE_GOLD,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if minimum >= maximum:
            raise ValueError("parameter minimum must be less than maximum")
        self.minimum_value = int(minimum)
        self.maximum_value = int(maximum)
        self.default_value = int(value)
        self._accent = accent

        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(4)
        marker = QLabel("▌", self)
        marker.setStyleSheet(f"color: {accent};")
        title_label = QLabel(title, self)
        title_label.setProperty("role", "gold")
        title_row.addWidget(marker)
        title_row.addWidget(title_label)
        title_row.addStretch(1)
        self.reset_button = QToolButton(self)
        self.reset_button.setText("↺")
        self.reset_button.setAutoRaise(True)
        self.reset_button.setFixedSize(24, 22)
        self.reset_button.setToolTip(f"Reset {title} to {value}")
        title_row.addWidget(self.reset_button)

        range_row = QHBoxLayout()
        range_row.setContentsMargins(0, 0, 0, 0)
        range_row.setSpacing(3)
        self.minimum_label = QLabel(str(minimum), self)
        maximum_text = f"+{maximum}" if maximum > 0 else str(maximum)
        self.maximum_label = QLabel(maximum_text, self)
        for label in (self.minimum_label, self.maximum_label):
            label.setProperty("role", "muted")
            label.setFixedWidth(32)
        self.minimum_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.maximum_label.setAlignment(Qt.AlignmentFlag.AlignRight)

        self.slider = CenterTickSlider(self)
        self.slider.setOrientation(Qt.Orientation.Horizontal)
        self.slider.setRange(minimum, maximum)
        self.slider.setValue(value)
        self.slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.slider.setTickInterval(max(1, max(abs(minimum), abs(maximum))))
        self.slider.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.number = QSpinBox(self)
        self.number.setRange(minimum, maximum)
        self.number.setValue(value)
        self.number.setFixedWidth(60)
        self.number.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.number.setKeyboardTracking(True)
        self.number.setToolTip(f"{title} value ({minimum} to {maximum})")
        range_row.addWidget(self.minimum_label)
        range_row.addWidget(self.slider, 1)
        range_row.addWidget(self.maximum_label)
        range_row.addWidget(self.number)

        self.helper_label = QLabel(helper, self)
        self.helper_label.setProperty("role", "muted")
        self.helper_label.setWordWrap(True)
        self.helper_label.setVisible(bool(helper))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 2)
        layout.setSpacing(1)
        layout.addLayout(title_row)
        layout.addLayout(range_row)
        layout.addWidget(self.helper_label)

        self.slider.valueChanged.connect(self.number.setValue)
        self.slider.valueChanged.connect(self.valueChanged)
        self.number.valueChanged.connect(self.slider.setValue)
        self.reset_button.clicked.connect(lambda: self.setValue(self.default_value))

    def value(self) -> int:
        return self.slider.value()

    def setValue(self, value: int) -> None:
        self.slider.setValue(int(value))

    def setEnabled(self, enabled: bool) -> None:
        super().setEnabled(enabled)
        self.slider.setEnabled(enabled)
        self.number.setEnabled(enabled)
        self.reset_button.setEnabled(enabled)


class AdvancedPanel(QWidget):
    """Collapsible editor for the source-compatible AdvancedParameters fields."""

    changed = pyqtSignal()

    _PERCENT_FIELDS = (
        ("texture_scale", "Texture scale"),
        ("clarity_scale", "Clarity scale"),
        ("dehaze_veil_size", "Veil size"),
        ("dehaze_veil_strength", "Veil strength"),
        ("dehaze_highlight_protect", "Highlight protect"),
        ("dehaze_compact_protect", "Compact protect"),
        ("dehaze_veil_confidence", "Veil confidence"),
        ("dehaze_color_restore", "Color restore"),
        ("dehaze_haze_add_back", "Haze add-back"),
        ("sky_protection_strength", "Sky protection"),
        ("dark_patch_guard_strength", "Dark patch guard"),
        ("star_protection_strength", "Star protection"),
        ("halo_protection_strength", "Halo protection"),
        ("protection_softness", "Protection softness"),
        ("overall_protection_strength", "Overall protection"),
    )

    def __init__(
        self, values: AdvancedParameters | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._restoring = False
        self.toggle_button = QToolButton(self)
        self.toggle_button.setText("Advanced settings")
        self.toggle_button.setCheckable(True)
        self.toggle_button.setChecked(False)
        self.toggle_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.toggle_button.setArrowType(Qt.ArrowType.RightArrow)
        self.toggle_button.toggled.connect(self._toggle_body)

        self.body = QWidget(self)
        self.body.setVisible(False)
        grid = QGridLayout(self.body)
        grid.setContentsMargins(8, 3, 8, 6)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(2)
        self._spins: dict[str, QDoubleSpinBox] = {}
        for index, (name, label_text) in enumerate(self._PERCENT_FIELDS):
            label = QLabel(label_text, self.body)
            label.setProperty("role", "muted")
            spin = QDoubleSpinBox(self.body)
            spin.setRange(50.0, 150.0)
            spin.setSingleStep(1.0)
            spin.setDecimals(0)
            spin.setSuffix("%")
            spin.setFixedWidth(76)
            spin.setAlignment(Qt.AlignmentFlag.AlignRight)
            self._spins[name] = spin
            column = index // 8
            row = index % 8
            grid.addWidget(label, row, column * 2)
            grid.addWidget(spin, row, column * 2 + 1)
            spin.valueChanged.connect(self._emit_changed)

        response_label = QLabel("Clarity response", self.body)
        response_label.setProperty("role", "muted")
        self.clarity_response = QComboBox(self.body)
        self.clarity_response.addItem("Light", "light")
        self.clarity_response.addItem("Balanced", "balanced")
        self.clarity_response.addItem("Strong", "strong")
        self.clarity_response.setFixedWidth(104)
        self.clarity_response.currentIndexChanged.connect(self._emit_changed)
        grid.addWidget(response_label, 8, 0)
        grid.addWidget(self.clarity_response, 8, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(1)
        layout.addWidget(self.toggle_button)
        layout.addWidget(self.body)
        self.set_values(values or AdvancedParameters(), emit=False)

    def _toggle_body(self, expanded: bool) -> None:
        self.body.setVisible(expanded)
        self.toggle_button.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        )

    def _emit_changed(self) -> None:
        if not self._restoring:
            self.changed.emit()

    def values(self) -> AdvancedParameters:
        data: dict[str, Any] = {
            name: spin.value() for name, spin in self._spins.items()
        }
        data["clarity_response"] = self.clarity_response.currentData()
        return AdvancedParameters(**data)

    def set_values(self, values: AdvancedParameters, *, emit: bool = True) -> None:
        self._restoring = True
        try:
            for name, spin in self._spins.items():
                spin.setValue(getattr(values, name))
            index = self.clarity_response.findData(values.clarity_response)
            self.clarity_response.setCurrentIndex(max(0, index))
        finally:
            self._restoring = False
        if emit:
            self.changed.emit()

    @property
    def field_widgets(self) -> dict[str, QDoubleSpinBox]:
        return dict(self._spins)


def make_checkbox(
    text: str,
    parent: QWidget | None = None,
    *,
    checked: bool = False,
    tooltip: str = "",
) -> QCheckBox:
    """Create a consistently sized checkbox for dense protection panels."""

    checkbox = QCheckBox(text, parent)
    checkbox.setChecked(checked)
    if tooltip:
        checkbox.setToolTip(tooltip)
    return checkbox


__all__ = [
    "AdvancedPanel",
    "CenterTickSlider",
    "ParameterControl",
    "SectionPanel",
    "make_checkbox",
]
