"""ACE for Siril main window and UI-to-workflow orchestration."""

from __future__ import annotations

from typing import Any

import numpy as np
from PyQt6.QtCore import QSignalBlocker, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QCloseEvent, QImage, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStatusBar,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from ..core.engine import CancellationToken, ProcessingCancelled
from ..core.lasso import build_lasso_weight_map
from ..core.resampling import downsample_rgb_antialias
from ..models import (
    ACE_REFERENCE_VERSION,
    EffectParameters,
    LassoGeometry,
    LassoPoint,
    ProcessingRecipe,
    ProtectionParameters,
    SourceSnapshot,
)
from ..recipe_io import RecipeFormatError, load_recipe, save_recipe
from ..siril_adapter import SirilAdapter
from ..version import __version_label__
from ..workflow import (
    PreviewCoordinator,
    PreviewDisplayState,
    PreviewRequest,
    ProgressEvent,
    apply_recipe,
)
from .controls import (
    AdvancedPanel,
    OverlayScrollArea,
    ParameterControl,
    SectionPanel,
    VisibleArrowSpinBox,
)
from .pass_viewer import PassViewer
from .preview_canvas import PreviewCanvas
from .state import EditorState
from .theme import ACE_GOLD_BRIGHT, SIRIL_ACE_STYLE

PREVIEW_TABS = (
    "Preview",
    "Texture",
    "Clarity",
    "Dehaze",
    "Delta",
    "Lasso",
    "Star",
    "Edit",
)


class AceWindow(QMainWindow):
    """Main-thread Qt window; numerical work is delegated to PreviewCoordinator."""

    preview_ready = pyqtSignal(object, object)
    preview_failed = pyqtSignal(object, object)
    preview_progress = pyqtSignal(object, object)
    apply_ready = pyqtSignal(object)
    apply_failed = pyqtSignal(object)
    apply_progress = pyqtSignal(object)

    def __init__(
        self,
        adapter: SirilAdapter,
        source: SourceSnapshot,
        *,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.adapter = adapter
        self.source = source
        self.editor_state = EditorState()
        self._restoring = False
        self._apply_in_progress = False
        self._apply_host_write_started = False
        self._apply_token: CancellationToken | None = None
        self._close_after_apply = False
        self._show_before = False
        self._desired_preview_state: PreviewDisplayState | None = None
        self._working_preview_state: PreviewDisplayState | None = None
        self._current_preview_state: PreviewDisplayState | None = None
        self._working_result: Any | None = None
        self._latest_preview_request_id = 0
        self._selected_pass_index: int | None = None
        self._diagnostic_pixmaps: dict[str, QPixmap] = {}
        self._diagnostic_region: tuple[int, int, int, int] | None = None

        self.setWindowTitle("Astro Contrast Enhancer for Siril")
        self.setMinimumSize(980, 620)
        self.resize(1360, 780)
        self.setStyleSheet(SIRIL_ACE_STYLE)

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(160)
        self._preview_timer.timeout.connect(self._request_preview)
        self._coordinator = PreviewCoordinator(
            on_result=lambda request, result: self.preview_ready.emit(request, result),
            on_error=lambda request, error: self.preview_failed.emit(request, error),
            on_progress=lambda request, progress: self.preview_progress.emit(
                request, progress
            ),
        )
        self.preview_ready.connect(self._show_preview)
        self.preview_failed.connect(self._show_preview_error)
        self.preview_progress.connect(self._show_progress)
        self.apply_ready.connect(self._show_apply_result)
        self.apply_failed.connect(self._show_apply_error)
        self.apply_progress.connect(self._show_apply_progress)
        self._build_widgets()
        self._request_preview()

    def _build_widgets(self) -> None:
        central = QWidget(self)
        root = QVBoxLayout(central)
        root.setContentsMargins(7, 6, 7, 4)
        root.setSpacing(5)

        root.addWidget(self._build_header(), 0)

        body = QSplitter(Qt.Orientation.Horizontal, central)
        body.setChildrenCollapsible(False)
        left = self._build_left_sidebar(body)
        center = self._build_preview_panel(body)
        right = self._build_right_sidebar(body)
        body.addWidget(left)
        body.addWidget(center)
        body.addWidget(right)
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        body.setStretchFactor(2, 0)
        body.setSizes([290, 805, 245])
        root.addWidget(body, 1)

        action_bar = QHBoxLayout()
        action_bar.setContentsMargins(0, 2, 0, 0)
        self.session_label = QLabel(self._session_text(), central)
        self.session_label.setProperty("role", "muted")
        action_bar.addWidget(self.session_label)
        action_bar.addStretch(1)
        self.close_button = QPushButton("Close", central)
        self.apply_current_button = QPushButton("Apply", central)
        self.apply_current_button.setDefault(True)
        self.close_button.setToolTip("Close ACE without changing the Siril image")
        self.apply_current_button.setToolTip(
            "Apply the displayed recipe to the active Siril image and close ACE"
        )
        action_bar.addWidget(self.close_button)
        action_bar.addWidget(self.apply_current_button)
        root.addLayout(action_bar)
        self.close_button.clicked.connect(self.close)
        self.apply_current_button.clicked.connect(self._apply_current_image)

        self.setCentralWidget(central)
        self._status_bar = QStatusBar(self)
        self.setStatusBar(self._status_bar)
        self._progress_bar = QProgressBar(self)
        self._progress_bar.setRange(0, 0)
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setFixedWidth(120)
        self._progress_bar.setVisible(False)
        self._status_bar.addPermanentWidget(self._progress_bar)
        self._status_bar.showMessage("Ready")
        self._create_menu()
        self._sync_from_state()

    def _build_header(self) -> QWidget:
        header = SectionPanel("", self)
        header.title_label.hide()
        header.setProperty("role", "panel")
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        title_column = QVBoxLayout()
        title_column.setContentsMargins(0, 0, 0, 0)
        title_column.setSpacing(0)
        title_line = QHBoxLayout()
        title_line.setContentsMargins(0, 0, 0, 0)
        title_line.setSpacing(0)
        title_line.setAlignment(Qt.AlignmentFlag.AlignLeft)
        title = QLabel("Astro Contrast Enhancer", header.body)
        title.setProperty("role", "gold")
        title.setStyleSheet("font-size: 16px; font-weight: 700;")
        title.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        title_metadata = QLabel(
            (
                f"  •  ACE for Siril {__version_label__}  •  "
                "Port by Bryan Duke  •  "
                f'<a href="https://acceleroto.com" '
                f'style="color: {ACE_GOLD_BRIGHT};">acceleroto.com</a>  •  '
                f"ACE reference {ACE_REFERENCE_VERSION}"
            ),
            header.body,
        )
        title_metadata.setProperty("role", "muted")
        title_metadata.setTextFormat(Qt.TextFormat.RichText)
        title_metadata.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
        )
        title_metadata.setOpenExternalLinks(True)
        title_metadata.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        subtitle = QLabel(
            (
                "Multi-scale local contrast for astrophotography  •  "
                "Original ACE project author: Patrick A. Cosgrove  •  "
                f'<a href="https://cosgrovescosmos.com" '
                f'style="color: {ACE_GOLD_BRIGHT};">cosgrovescosmos.com</a>'
            ),
            header.body,
        )
        subtitle.setProperty("role", "muted")
        subtitle.setTextFormat(Qt.TextFormat.RichText)
        subtitle.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByKeyboard
        )
        subtitle.setOpenExternalLinks(True)
        subtitle.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        title_line.addWidget(title)
        title_line.addWidget(title_metadata)
        title_column.addLayout(title_line)
        title_column.addWidget(subtitle)
        top.addLayout(title_column)
        top.addStretch(1)

        mode_box = QWidget(header.body)
        mode_layout = QHBoxLayout(mode_box)
        mode_layout.setContentsMargins(4, 1, 4, 1)
        mode_layout.setSpacing(7)
        mode_label = QLabel("Mode:", mode_box)
        mode_label.setProperty("role", "muted")
        self.starless_radio = QRadioButton("Starless", mode_box)
        self.stars_radio = QRadioButton("Stars Present", mode_box)
        self.starless_radio.setChecked(True)
        self.starless_radio.setToolTip(
            "Process a starless image; star-specific protection is inactive"
        )
        self.stars_radio.setToolTip(
            "Process an image containing stars and protect star cores/halos"
        )
        self.input_mode_group = QButtonGroup(mode_box)
        self.input_mode_group.addButton(self.starless_radio)
        self.input_mode_group.addButton(self.stars_radio)
        mode_layout.addWidget(mode_label)
        mode_layout.addWidget(self.starless_radio)
        mode_layout.addWidget(self.stars_radio)
        top.addWidget(mode_box)

        about = QPushButton("About", header.body)
        about.clicked.connect(self._show_about)
        top.addWidget(about)
        header.body_layout.addLayout(top)
        header.setMinimumHeight(48)

        self.starless_radio.toggled.connect(self._on_protection_changed)
        self.stars_radio.toggled.connect(self._on_protection_changed)
        return header

    def _build_left_sidebar(self, parent: QWidget) -> QWidget:
        scroll, content, layout = self._scroll_sidebar(parent)

        self.enhancement_panel = SectionPanel("Enhancement", content)
        enhancement = self.enhancement_panel.body_layout
        texture = ParameterControl(
            "Texture",
            -100,
            100,
            helper="Fine detail and crisp structure",
            parent=content,
        )
        clarity = ParameterControl(
            "Clarity",
            -150,
            150,
            helper="Midtone depth and structure",
            parent=content,
        )
        dehaze = ParameterControl(
            "Dehaze",
            -100,
            100,
            helper="Broad veil, contrast, and color depth",
            parent=content,
        )
        self.texture_control = texture
        self.clarity_control = clarity
        self.dehaze_control = dehaze
        self.texture_slider = texture.slider
        self.texture_input = texture.number
        self.clarity_slider = clarity.slider
        self.clarity_input = clarity.number
        self.dehaze_slider = dehaze.slider
        self.dehaze_input = dehaze.number
        for control in (texture, clarity, dehaze):
            enhancement.addWidget(control)
            control.valueChanged.connect(self._on_effect_changed)
        self.advanced_panel = AdvancedPanel(parent=content)
        self.advanced_panel.changed.connect(self._on_advanced_changed)
        self.reset_button = QPushButton("Reset", content)
        self.reset_button.setToolTip("Reset the complete ACE recipe")
        self.reset_button.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        button_height = max(
            self.reset_button.sizeHint().height(),
            self.advanced_panel.toggle_button.sizeHint().height(),
        )
        self.reset_button.setFixedHeight(button_height)
        self.advanced_panel.toggle_button.setFixedHeight(button_height)
        self.reset_button.clicked.connect(self._reset_controls)
        self.advanced_panel.header_layout.insertWidget(0, self.reset_button)
        enhancement.addWidget(self.advanced_panel)
        layout.addWidget(self.enhancement_panel)

        local_panel = SectionPanel("Local Selection", content)
        local_layout = local_panel.body_layout
        first_row = QHBoxLayout()
        self.local_new_button = QPushButton("New", content)
        self.local_clear_button = QPushButton("Clear", content)
        self.local_finish_button = QPushButton("Finish", content)
        self.local_commit_button = QPushButton("Commit", content)
        for button in (
            self.local_new_button,
            self.local_clear_button,
            self.local_finish_button,
            self.local_commit_button,
        ):
            first_row.addWidget(button)
        local_layout.addLayout(first_row)
        second_row = QHBoxLayout()
        self.local_invert_button = QPushButton("Invert", content)
        self.local_refine_button = QPushButton("Refine", content)
        second_row.addWidget(self.local_invert_button)
        second_row.addWidget(self.local_refine_button)
        local_layout.addLayout(second_row)
        third_row = QHBoxLayout()
        self.local_expand_button = QPushButton("Expand", content)
        self.local_contract_button = QPushButton("Contract", content)
        third_row.addWidget(self.local_expand_button)
        third_row.addWidget(self.local_contract_button)
        local_layout.addLayout(third_row)
        for button, tip in (
            (
                self.local_refine_button,
                (
                    "Refine is reserved until Siril-safe geometry refinement "
                    "is implemented"
                ),
            ),
            (
                self.local_expand_button,
                "Expand is reserved until the upstream geometry contract is verified",
            ),
            (
                self.local_contract_button,
                "Contract is reserved until the upstream geometry contract is verified",
            ),
        ):
            button.setEnabled(False)
            button.setToolTip(tip)

        feather_row = QHBoxLayout()
        feather_label = QLabel("Feather / roll-off", content)
        feather_label.setProperty("role", "muted")
        self.feather_slider = QSlider(Qt.Orientation.Horizontal, content)
        self.feather_slider.setRange(0, 150)
        self.feather_slider.setValue(75)
        self.feather_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.feather_slider.setTickInterval(25)
        self.feather_input = VisibleArrowSpinBox(content)
        self.feather_input.setRange(0, 150)
        self.feather_input.setValue(75)
        self.feather_input.setSuffix(" px")
        self.feather_input.setFixedWidth(72)
        feather_row.addWidget(feather_label)
        feather_row.addWidget(self.feather_slider, 1)
        feather_row.addWidget(self.feather_input)
        local_layout.addLayout(feather_row)
        overlay_row = QHBoxLayout()
        self.protected_overlay_checkbox = QCheckBox("Protected Overlay", content)
        self.protected_overlay_checkbox.setToolTip(
            "Show the protected area outside the active or selected local lasso"
        )
        self.protected_overlay_combo = QComboBox(content)
        self.protected_overlay_combo.addItem("Low", 0.25)
        self.protected_overlay_combo.addItem("Med", 0.45)
        self.protected_overlay_combo.addItem("High", 0.70)
        self.protected_overlay_combo.setCurrentIndex(1)
        self.protected_overlay_combo.setToolTip(
            "Choose the display opacity of the local protected-area hatch"
        )
        self.protected_overlay_combo.setEnabled(False)
        overlay_row.addWidget(self.protected_overlay_checkbox)
        overlay_row.addWidget(self.protected_overlay_combo, 1)
        local_layout.addLayout(overlay_row)
        self.local_status_label = QLabel("No local selection", content)
        self.local_status_label.setProperty("role", "muted")
        self.local_status_label.setWordWrap(True)
        local_layout.addWidget(self.local_status_label)
        self.local_cancel_button = QPushButton("Cancel edit", content)
        self.local_cancel_button.setEnabled(False)
        local_layout.addWidget(self.local_cancel_button)
        self.local_new_button.clicked.connect(self._begin_local_edit)
        self.local_clear_button.clicked.connect(self._clear_local_lasso)
        self.local_finish_button.clicked.connect(self._finish_local_lasso)
        self.local_commit_button.clicked.connect(self._commit_local_edit)
        self.local_invert_button.clicked.connect(self._invert_local_lasso)
        self.local_cancel_button.clicked.connect(self._cancel_local_edit)
        self.feather_slider.valueChanged.connect(self.feather_input.setValue)
        self.feather_input.valueChanged.connect(self.feather_slider.setValue)
        self.feather_slider.valueChanged.connect(self._on_feather_changed)
        self.protected_overlay_checkbox.toggled.connect(
            self._on_protected_overlay_changed
        )
        self.protected_overlay_combo.currentIndexChanged.connect(
            lambda _index: self._refresh_preview_display()
        )
        layout.addWidget(local_panel)
        layout.addStretch(1)
        return scroll

    def _build_preview_panel(self, parent: QWidget) -> QWidget:
        panel = QWidget(parent)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(3)

        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(0, 0, 0, 0)
        self.preview_tabs = QTabBar(panel)
        self.preview_tabs.setExpanding(False)
        self.preview_tabs.setUsesScrollButtons(True)
        for tab in PREVIEW_TABS:
            self.preview_tabs.addTab(tab)
        self.preview_tabs.currentChanged.connect(self._on_preview_tab_changed)
        self.preview_tabs.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
        )
        toolbar.addWidget(self.preview_tabs)
        toolbar.addStretch(1)
        self.cancel_button = QPushButton("Cancel preview", panel)
        self.cancel_button.setFixedWidth(self.cancel_button.sizeHint().width())
        self.cancel_button.setToolTip("Cancel the current preview render")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._cancel_current_operation)
        toolbar.addWidget(self.cancel_button)
        self.preview_button = QPushButton("Refresh", panel)
        self.preview_button.setToolTip("Render the current recipe now")
        self.preview_button.clicked.connect(self._request_preview)
        toolbar.addWidget(self.preview_button)
        self.before_after_button = QPushButton("Before", panel)
        self.before_after_button.setCheckable(True)
        self.before_after_button.setFixedWidth(
            self.before_after_button.sizeHint().width()
        )
        self.before_after_button.setToolTip(
            "Toggle the source image and current result"
        )
        self.before_after_button.toggled.connect(self._set_before_after)
        toolbar.addWidget(self.before_after_button)
        self.detail_loupe_button = QPushButton("Loupe", panel)
        self.detail_loupe_button.setEnabled(False)
        self.detail_loupe_button.setToolTip(
            "Detail Loupe needs a Siril pixel-readout contract and is not active yet"
        )
        toolbar.addWidget(self.detail_loupe_button)
        layout.addLayout(toolbar)

        self.preview_canvas = PreviewCanvas(panel)
        source_height, source_width, _ = self.source.rgb.shape
        self.preview_canvas.set_source_size(source_width, source_height)
        self.preview_canvas.lasso_changed.connect(self._on_lasso_changed)
        self.preview_canvas.source_position_changed.connect(
            self._on_source_position_changed
        )
        layout.addWidget(self.preview_canvas, 1)

        zoom_controls = QWidget(panel)
        zoom_controls.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        zoom_controls_layout = QGridLayout(zoom_controls)
        zoom_controls_layout.setContentsMargins(0, 0, 0, 0)
        zoom_controls_layout.setSpacing(0)
        zoom_group = QWidget(zoom_controls)
        zoom_group_layout = QHBoxLayout(zoom_group)
        zoom_group_layout.setContentsMargins(0, 0, 0, 0)
        zoom_group_layout.setSpacing(3)
        self.zoom_out_button = QPushButton("−", panel)
        self.zoom_fit_button = QPushButton("Fit", panel)
        self.zoom_one_button = QPushButton("1:1", panel)
        self.zoom_in_button = QPushButton("+", panel)
        self.zoom_readout = QLabel("Fit", zoom_group)
        self.cursor_readout = QLabel("", zoom_controls)
        for button in (
            self.zoom_out_button,
            self.zoom_fit_button,
            self.zoom_one_button,
            self.zoom_in_button,
        ):
            button.setFixedHeight(26)
        self.zoom_out_button.setFixedWidth(32)
        self.zoom_in_button.setFixedWidth(32)
        self.zoom_one_button.setFixedWidth(38)
        self.zoom_out_button.setToolTip("Zoom out")
        self.zoom_fit_button.setToolTip("Fit preview to window")
        self.zoom_one_button.setToolTip("Display source pixels at 100%")
        self.zoom_in_button.setToolTip("Zoom in")
        self.zoom_readout.setFixedWidth(78)
        self.zoom_readout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cursor_readout.setProperty("role", "muted")
        self.cursor_readout.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.cursor_readout.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed
        )
        self.cursor_readout.setVisible(False)
        zoom_group_layout.addWidget(self.zoom_out_button)
        zoom_group_layout.addWidget(self.zoom_fit_button)
        zoom_group_layout.addWidget(self.zoom_one_button)
        zoom_group_layout.addWidget(self.zoom_in_button)
        zoom_group_layout.addWidget(self.zoom_readout)
        zoom_controls_layout.addWidget(zoom_group, 0, 0, Qt.AlignmentFlag.AlignCenter)
        zoom_controls_layout.addWidget(
            self.cursor_readout,
            0,
            0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        layout.addWidget(zoom_controls)
        self.zoom_out_button.clicked.connect(self.preview_canvas.zoom_out)
        self.zoom_fit_button.clicked.connect(self.preview_canvas.reset_view)
        self.zoom_one_button.clicked.connect(self._zoom_one_to_one)
        self.zoom_in_button.clicked.connect(self.preview_canvas.zoom_in)
        self.preview_canvas.zoom_changed.connect(self._show_zoom)
        self.preview_canvas.view_changed.connect(self._schedule_view_preview)
        self._show_zoom(self.preview_canvas.zoom_factor)
        return panel

    def _build_right_sidebar(self, parent: QWidget) -> QWidget:
        scroll, content, layout = self._scroll_sidebar(parent)

        protection_panel = SectionPanel("Protection", content)
        protection_layout = protection_panel.body_layout
        self.background_protection_checkbox = QCheckBox(
            "Background protection", content
        )
        self.background_protection_checkbox.setChecked(True)
        self.background_protection_checkbox.setToolTip(
            "Protect broad sky/background structure from aggressive adjustment"
        )
        self.dark_patch_checkbox = QCheckBox("Prevent dark patches", content)
        self.dark_patch_checkbox.setChecked(True)
        self.dark_patch_checkbox.setToolTip(
            "Keep negative adjustments above the local background floor"
        )
        self.star_protection_checkbox = QCheckBox("Star protection", content)
        self.star_protection_checkbox.setChecked(True)
        self.star_protection_checkbox.setToolTip(
            "Protect compact star cores when Stars present is selected"
        )
        self.halo_protection_checkbox = QCheckBox("Halo protection", content)
        self.halo_protection_checkbox.setChecked(True)
        self.halo_protection_checkbox.setToolTip(
            "Extend star protection through detected halos"
        )
        self.background_checkbox = self.background_protection_checkbox
        self.sky_protection_checkbox = self.background_protection_checkbox
        self.prevent_dark_checkbox = self.dark_patch_checkbox
        self.star_checkbox = self.star_protection_checkbox
        self.halo_checkbox = self.halo_protection_checkbox
        for checkbox in (
            self.background_protection_checkbox,
            self.dark_patch_checkbox,
            self.star_protection_checkbox,
            self.halo_protection_checkbox,
        ):
            protection_layout.addWidget(checkbox)
            checkbox.stateChanged.connect(self._on_protection_changed)
        layout.addWidget(protection_panel)

        local_edit_panel = SectionPanel("Local Edit", content)
        self.local_edit_mode_label = QLabel("Mode: Full image", content)
        self.local_edit_state_label = QLabel("No pending adjustment", content)
        for label in (self.local_edit_mode_label, self.local_edit_state_label):
            label.setProperty("role", "muted")
            label.setWordWrap(True)
            local_edit_panel.body_layout.addWidget(label)
        layout.addWidget(local_edit_panel)

        self.pass_viewer = PassViewer(content)
        self.pass_viewer.delete_requested.connect(self._delete_local_pass)
        self.pass_viewer.clear_requested.connect(self._clear_local_passes)
        self.pass_viewer.pass_selected.connect(self._select_pass)
        layout.addWidget(self.pass_viewer)

        output = SectionPanel("Output", content)
        output_layout = output.body_layout
        self.save_new_button = QPushButton("Save New Image", content)
        self.apply_target_button = QPushButton("Apply to Target", content)
        self.save_mask_button = QPushButton("Save Current Mask", content)
        self.revert_button = QPushButton("Revert", content)
        self.save_mask_button.setEnabled(False)
        self.revert_button.setEnabled(False)
        self.save_mask_button.setToolTip(
            "Siril mask export is deferred until its host-side mask contract is defined"
        )
        self.revert_button.setToolTip(
            "Revert is provided by Siril's undo history after a successful Apply"
        )
        output_layout.addWidget(self.save_new_button)
        output_layout.addWidget(self.apply_target_button)
        output_layout.addWidget(self.save_mask_button)
        output_layout.addWidget(self.revert_button)
        self.save_new_button.clicked.connect(self._apply_new_result)
        self.apply_target_button.clicked.connect(self._apply_current_image)
        # Keep the original public name used by the first vertical slice.
        self.apply_button = self.save_new_button
        layout.addWidget(output)
        layout.addStretch(1)
        return scroll

    @staticmethod
    def _scroll_sidebar(parent: QWidget) -> tuple[QScrollArea, QWidget, QVBoxLayout]:
        scroll = OverlayScrollArea(parent)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget(scroll)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(5)
        scroll.setWidget(content)
        scroll.setMinimumWidth(220)
        scroll.setMaximumWidth(320)
        return scroll, content, layout

    def _create_menu(self) -> None:
        menu_bar = self.menuBar()
        if menu_bar is None:
            return
        ace_menu = menu_bar.addMenu("ACE")
        if ace_menu is None:
            return
        reset = QAction("Reset controls", self)
        reset.triggered.connect(self._reset_controls)
        ace_menu.addAction(reset)
        cancel_edit = QAction("Cancel local edit", self)
        cancel_edit.triggered.connect(self._cancel_local_edit)
        ace_menu.addAction(cancel_edit)
        display_menu = menu_bar.addMenu("Display")
        if display_menu is None:
            return
        fit = QAction("Fit preview", self)
        fit.triggered.connect(self.preview_canvas.reset_view)
        display_menu.addAction(fit)
        before = QAction("Toggle Before / After", self)
        before.triggered.connect(self.before_after_button.toggle)
        display_menu.addAction(before)
        help_menu = menu_bar.addMenu("Help")
        if help_menu is None:
            return
        about = QAction("About ACE for Siril", self)
        about.triggered.connect(self._show_about)
        help_menu.addAction(about)

    def _current_recipe(self) -> ProcessingRecipe:
        return self.editor_state.recipe(include_pending=True)

    def _desired_state(
        self,
        *,
        recipe: ProcessingRecipe | None = None,
        source_region: tuple[int, int, int, int] | None = None,
    ) -> PreviewDisplayState:
        selected_recipe = recipe or self._current_recipe()
        selected_region = (
            source_region
            if source_region is not None
            else self.preview_canvas.source_region()
        )
        return PreviewDisplayState(
            source_fingerprint=self.source.fingerprint,
            recipe_key=selected_recipe.to_json(),
            source_region=selected_region,
        )

    def _mark_preview_pending(self) -> PreviewDisplayState:
        state = self._desired_state()
        self._desired_preview_state = state
        if self._show_before:
            self._refresh_preview_display()
        elif (
            self._working_preview_state is None
            or self._working_preview_state.content_key != state.content_key
        ):
            self._current_preview_state = None
            self.preview_canvas.clear_frame()
        return state

    def _schedule_preview(self) -> None:
        self._schedule_edit_preview()

    def _schedule_edit_preview(self) -> None:
        if self._apply_in_progress or self._restoring:
            return
        if self._show_before:
            self.before_after_button.setChecked(False)
        self._mark_preview_pending()
        self._preview_timer.start()

    def _schedule_view_preview(self) -> None:
        if self._apply_in_progress:
            return
        self._mark_preview_pending()
        self._preview_timer.start()

    def _set_before_after(self, show_before: bool) -> None:
        self._show_before = bool(show_before)
        self.editor_state.show_before = self._show_before
        self.before_after_button.setText("After" if self._show_before else "Before")
        if self._restoring:
            return
        if self._desired_preview_state is None:
            self._desired_preview_state = self._desired_state()
        self._refresh_preview_display()

    def _request_preview(self) -> None:
        if self._apply_in_progress:
            return
        recipe = self._current_recipe()
        source_region = self.preview_canvas.source_region()
        self._desired_preview_state = self._desired_state(
            recipe=recipe, source_region=source_region
        )
        self._set_busy(True)
        try:
            request = self._coordinator.request_preview(
                self.source,
                recipe,
                source_region,
            )
        except RuntimeError as error:
            self._set_busy(False)
            self._status().showMessage(str(error))
        else:
            self._latest_preview_request_id = request.request_id
            self._desired_preview_state = PreviewDisplayState.from_request(
                request, show_before=self._show_before
            ).with_before(False)

    def _show_preview(self, request: PreviewRequest, result: Any) -> None:
        if request.request_id < self._latest_preview_request_id:
            return
        self._latest_preview_request_id = request.request_id
        state = PreviewDisplayState.from_request(request)
        desired = self._desired_preview_state
        if desired is not None and state.content_key != desired.content_key:
            return
        self._working_preview_state = state
        self._working_result = result
        self._diagnostic_region = request.source_region
        self._diagnostic_pixmaps = self._build_diagnostic_pixmaps(
            result, request.source_region
        )
        self._set_busy(False)
        self._refresh_preview_display(
            f"Preview {request.request_id} ready ({result.elapsed_ms:.0f} ms)"
        )

    def _show_preview_error(
        self, request: PreviewRequest, error: BaseException
    ) -> None:
        if request.request_id < self._latest_preview_request_id:
            return
        self._latest_preview_request_id = request.request_id
        desired = self._desired_preview_state
        if (
            desired is not None
            and PreviewDisplayState.from_request(request).content_key
            != desired.content_key
        ):
            return
        self._set_busy(False)
        self._status().showMessage(f"Preview failed: {error}")

    def _show_progress(self, request: PreviewRequest, progress: ProgressEvent) -> None:
        if self._apply_in_progress:
            return
        if request.request_id < self._latest_preview_request_id:
            return
        self._latest_preview_request_id = request.request_id
        self._set_busy(progress.stage in {"queued", "rendering"})
        self._status().showMessage(
            f"{progress.stage.title()} ({progress.completed}/{progress.total})"
        )

    def _set_busy(self, busy: bool) -> None:
        self._progress_bar.setVisible(busy)
        if hasattr(self, "cancel_button"):
            if self._apply_in_progress:
                self.cancel_button.setText("Cancel apply")
                self.cancel_button.setToolTip("Cancel the final apply render")
            else:
                self.cancel_button.setText("Cancel preview")
                self.cancel_button.setToolTip("Cancel the current preview render")
            self.cancel_button.setEnabled(
                bool(
                    busy
                    or (self._apply_in_progress and not self._apply_host_write_started)
                )
            )

    def _refresh_preview_display(self, ready_message: str | None = None) -> None:
        desired = self._desired_preview_state or self._desired_state()
        self._desired_preview_state = desired
        if self._show_before:
            self._current_preview_state = desired.with_before(True)
            self.preview_canvas.set_overlay_pixmap(None)
            self.preview_canvas.set_frame(
                self._source_preview_pixmap(desired.source_region),
                desired.source_region,
            )
            self._status().showMessage("Before")
            return

        working = self._working_preview_state
        if (
            self._working_result is None
            or working is None
            or working.content_key != desired.content_key
        ):
            self._current_preview_state = None
            self.preview_canvas.clear_frame()
            self._status().showMessage("After (preview pending…)")
            return

        self._current_preview_state = working.with_before(False)
        index = self.preview_tabs.currentIndex()
        tab_name = PREVIEW_TABS[index] if 0 <= index < len(PREVIEW_TABS) else "Preview"
        pixmap = self._diagnostic_pixmaps.get(tab_name)
        if pixmap is None:
            pixmap = self._pixmap_from_rgb(self._working_result.rgb)
        self.preview_canvas.set_frame(pixmap, working.source_region)
        self.preview_canvas.set_overlay_pixmap(
            self._protection_overlay_pixmap(),
            working.source_region,
            opacity=self._overlay_opacity(),
        )
        self._status().showMessage(ready_message or f"After • {tab_name}")

    def _source_preview_pixmap(
        self, source_region: tuple[int, int, int, int]
    ) -> QPixmap:
        x, y, width, height = source_region
        source_region_rgb = self.source.rgb[y : y + height, x : x + width, :]
        preview, _ = downsample_rgb_antialias(
            source_region_rgb, self._coordinator.preview_max_edge
        )
        return self._pixmap_from_rgb(preview)

    @staticmethod
    def _pixmap_from_rgb(rgb: np.ndarray) -> QPixmap:
        image = np.clip(np.asarray(rgb, dtype=np.float32) * 255.0 + 0.5, 0, 255)
        image = np.asarray(image, dtype=np.uint8)
        height, width, _ = image.shape
        image = np.ascontiguousarray(image)
        qimage = QImage(
            image.tobytes(),
            width,
            height,
            width * 3,
            QImage.Format.Format_RGB888,
        ).copy()
        return QPixmap.fromImage(qimage)

    @staticmethod
    def _pixmap_from_rgba(rgba: np.ndarray) -> QPixmap:
        image = np.ascontiguousarray(np.asarray(rgba, dtype=np.uint8))
        height, width, _ = image.shape
        qimage = QImage(
            image.tobytes(),
            width,
            height,
            width * 4,
            QImage.Format.Format_RGBA8888,
        ).copy()
        return QPixmap.fromImage(qimage)

    def _display_lasso_geometry(self) -> LassoGeometry | None:
        """Return only a lasso that is currently active or explicitly selected."""

        if self.editor_state.editing_local:
            geometry = self.editor_state.active_lasso
        elif self._selected_pass_index is not None:
            index = self._selected_pass_index
            geometry = (
                self.editor_state.local_passes[index].lasso
                if 0 <= index < len(self.editor_state.local_passes)
                else None
            )
        else:
            geometry = None
        if geometry is None or len(geometry.points) < 3:
            return None
        return geometry

    @staticmethod
    def _lasso_map_for_result(
        result: Any,
        source_region: tuple[int, int, int, int],
        geometry: LassoGeometry | None,
    ) -> np.ndarray:
        shape = np.asarray(result.rgb).shape[:2]
        if geometry is None:
            return np.zeros(shape, dtype=np.float32)
        x, y, width, height = source_region
        return build_lasso_weight_map(
            shape[1],
            shape[0],
            geometry,
            source_x0=x,
            source_y0=y,
            source_step_x=width / max(1, shape[1]),
            source_step_y=height / max(1, shape[0]),
        )

    def _build_diagnostic_pixmaps(
        self,
        result: Any,
        source_region: tuple[int, int, int, int],
    ) -> dict[str, QPixmap]:
        shape = np.asarray(result.rgb).shape[:2]
        zeros = np.zeros(shape, dtype=np.float32)
        ones = np.ones(shape, dtype=np.float32)
        frames: dict[str, QPixmap] = {"Preview": self._pixmap_from_rgb(result.rgb)}
        frames["Texture"] = self._pixmap_from_signed_map(
            getattr(result, "texture_map", zeros)
        )
        frames["Clarity"] = self._pixmap_from_signed_map(
            getattr(result, "clarity_map", zeros)
        )
        frames["Dehaze"] = self._pixmap_from_signed_map(
            getattr(result, "dehaze_map", zeros)
        )
        frames["Delta"] = self._pixmap_from_signed_map(
            getattr(result, "luminance_delta", zeros)
        )
        star_maps = getattr(result, "star_protection", None)
        star_mask = getattr(star_maps, "protection_mask", zeros)
        frames["Star"] = self._pixmap_from_mask(star_mask)
        allowed_weight = getattr(result, "allowed_weight", ones)
        frames["Edit"] = self._pixmap_from_mask(allowed_weight)
        lasso_map = self._lasso_map_for_result(
            result, source_region, self._display_lasso_geometry()
        )
        frames["Lasso"] = self._pixmap_from_mask(lasso_map)
        return frames

    @staticmethod
    def _pixmap_from_signed_map(values: np.ndarray) -> QPixmap:
        source = np.asarray(values, dtype=np.float32)
        finite = np.nan_to_num(source, nan=0.0, posinf=0.0, neginf=0.0)
        scale = float(np.percentile(np.abs(finite), 99.0)) if finite.size else 1.0
        scale = max(scale, 1.0e-6)
        centered = np.clip(0.5 + finite / (2.0 * scale), 0.0, 1.0)
        rgb = np.empty((*centered.shape, 3), dtype=np.float32)
        rgb[..., 0] = np.clip(centered * 1.35, 0.0, 1.0)
        rgb[..., 1] = np.clip(1.0 - np.abs(centered - 0.5) * 1.8, 0.0, 1.0)
        rgb[..., 2] = np.clip((1.0 - centered) * 1.35, 0.0, 1.0)
        return AceWindow._pixmap_from_rgb(rgb)

    @staticmethod
    def _pixmap_from_mask(values: np.ndarray) -> QPixmap:
        mask = np.clip(
            np.nan_to_num(np.asarray(values, dtype=np.float32), nan=0.0), 0.0, 1.0
        )
        rgba = np.empty((*mask.shape, 4), dtype=np.uint8)
        rgba[..., 0] = np.clip(210 * mask + 20, 0, 255)
        rgba[..., 1] = np.clip(170 * mask + 20, 0, 255)
        rgba[..., 2] = np.clip(55 * mask + 20, 0, 255)
        rgba[..., 3] = 255
        return AceWindow._pixmap_from_rgba(rgba)

    def _overlay_opacity(self) -> float:
        if not self.protected_overlay_checkbox.isChecked():
            return 0.0
        return float(self.protected_overlay_combo.currentData() or 0.0)

    def _protection_overlay_pixmap(self) -> QPixmap | None:
        opacity = self._overlay_opacity()
        geometry = self._display_lasso_geometry()
        if opacity <= 0 or self._working_result is None or geometry is None:
            return None
        source_region = (
            self._working_preview_state.source_region
            if self._working_preview_state is not None
            else (0, 0, self.source.rgb.shape[1], self.source.rgb.shape[0])
        )
        lasso_weight = self._lasso_map_for_result(
            self._working_result, source_region, geometry
        )
        mask = np.clip(1.0 - lasso_weight, 0.0, 1.0)
        height, width = mask.shape
        yy, xx = np.indices((height, width))
        hatch = ((xx + yy) // 4) % 2 == 0
        rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
        rgba[..., 0] = 180
        rgba[..., 1] = 184
        rgba[..., 2] = 190
        rgba[..., 3] = np.where(hatch, np.asarray(mask * 165.0, dtype=np.uint8), 0)
        return self._pixmap_from_rgba(rgba)

    def _on_protected_overlay_changed(self, checked: bool) -> None:
        self.protected_overlay_combo.setEnabled(
            bool(checked and self._display_lasso_geometry() is not None)
        )
        self._refresh_preview_display()

    def _on_preview_tab_changed(self, index: int) -> None:
        if 0 <= index < len(PREVIEW_TABS):
            self.editor_state.preview_mode = PREVIEW_TABS[index]
        self._refresh_preview_display()

    def _on_source_position_changed(self, point: LassoPoint) -> None:
        self.cursor_readout.setText(f"x {point.x:.0f}  y {point.y:.0f}")
        self.cursor_readout.setVisible(True)

    def _show_zoom(self, zoom: float) -> None:
        percent = self.preview_canvas.zoom_percent
        self.zoom_readout.setText(
            f"Fit ({percent:.0f}%)" if abs(zoom - 1.0) < 1.0e-6 else f"{percent:.0f}%"
        )

    def _zoom_one_to_one(self) -> None:
        fit_percent = max(1.0e-6, self.preview_canvas.zoom_percent)
        self.preview_canvas.set_zoom(100.0 / fit_percent)

    def _on_effect_changed(self, value: int) -> None:
        del value
        params = self.editor_state.visible_params
        self.editor_state.set_visible_params(
            EffectParameters(
                texture=self.texture_slider.value(),
                clarity=self.clarity_slider.value(),
                dehaze=self.dehaze_slider.value(),
                texture_mode=params.texture_mode,
                clarity_mode=params.clarity_mode,
                dehaze_mode=params.dehaze_mode,
            )
        )
        self._update_local_status()
        self._schedule_edit_preview()

    def _on_advanced_changed(self) -> None:
        self.editor_state.set_visible_advanced(self.advanced_panel.values())
        self._schedule_edit_preview()

    def _on_protection_changed(self) -> None:
        if self._restoring:
            return
        current = self.editor_state.visible_protection
        input_type = "stars" if self.stars_radio.isChecked() else "starless"
        self.editor_state.set_visible_protection(
            ProtectionParameters(
                protect_sky=self.background_protection_checkbox.isChecked(),
                prevent_dark=self.dark_patch_checkbox.isChecked(),
                input_type=input_type,
                protect_stars=self.star_protection_checkbox.isChecked(),
                protect_halos=self.halo_protection_checkbox.isChecked(),
            )
        )
        del current
        self._sync_protection_enabled()
        self._update_local_status()
        self._schedule_edit_preview()

    def _sync_protection_enabled(self) -> None:
        stars = self.stars_radio.isChecked()
        self.star_protection_checkbox.setEnabled(stars)
        self.halo_protection_checkbox.setEnabled(
            stars and self.star_protection_checkbox.isChecked()
        )

    def _sync_from_state(self) -> None:
        params = self.editor_state.visible_params
        self._restoring = True
        try:
            for control, value in (
                (self.texture_control, params.texture),
                (self.clarity_control, params.clarity),
                (self.dehaze_control, params.dehaze),
            ):
                QSignalBlocker(control.slider)
                QSignalBlocker(control.number)
                control.setValue(value)
            self.advanced_panel.set_values(
                self.editor_state.visible_advanced, emit=False
            )
            protection = self.editor_state.visible_protection
            for checkbox, checked in (
                (self.background_protection_checkbox, protection.protect_sky),
                (self.dark_patch_checkbox, protection.prevent_dark),
                (self.star_protection_checkbox, protection.protect_stars),
                (self.halo_protection_checkbox, protection.protect_halos),
            ):
                QSignalBlocker(checkbox)
                checkbox.setChecked(checked)
            QSignalBlocker(self.starless_radio)
            QSignalBlocker(self.stars_radio)
            self.starless_radio.setChecked(protection.input_type == "starless")
            self.stars_radio.setChecked(protection.input_type == "stars")
            if self.editor_state.active_lasso is not None:
                QSignalBlocker(self.feather_slider)
                QSignalBlocker(self.feather_input)
                value = round(self.editor_state.active_lasso.feather)
                self.feather_slider.setValue(value)
                self.feather_input.setValue(value)
            else:
                QSignalBlocker(self.feather_slider)
                QSignalBlocker(self.feather_input)
                self.feather_slider.setValue(75)
                self.feather_input.setValue(75)
        finally:
            self._restoring = False
        self._sync_protection_enabled()
        self._update_local_status()

    def _update_local_status(self) -> None:
        editing = self.editor_state.editing_local
        geometry = self.editor_state.active_lasso
        valid = geometry is not None and geometry.is_valid
        effect = self.editor_state.active_local_params
        has_effect = effect is not None and effect.has_effect
        if not editing:
            self.local_status_label.setText(
                f"{len(self.editor_state.local_passes)} committed local pass(es)"
                if self.editor_state.local_passes
                else "No local selection"
            )
            self.local_edit_mode_label.setText("Mode: Full image")
            self.local_edit_state_label.setText("No pending adjustment")
        else:
            if geometry is None or len(geometry.points) < 3:
                geometry_text = "draw a polygon"
            elif valid:
                geometry_text = f"{len(geometry.points)} points"
            else:
                geometry_text = "selection too small"
            effect_text = (
                "effect set" if has_effect else "set Texture, Clarity, or Dehaze"
            )
            self.local_status_label.setText(
                f"Editing local area: {geometry_text}; {effect_text}"
            )
            self.local_edit_mode_label.setText("Mode: Lasso")
            self.local_edit_state_label.setText(
                "Lasso active • pending preview" if valid else "Lasso: active"
            )
        self.local_cancel_button.setEnabled(editing)
        self.local_commit_button.setEnabled(editing and valid and has_effect)
        self.local_clear_button.setEnabled(editing)
        self.local_invert_button.setEnabled(editing and geometry is not None)
        self.local_finish_button.setEnabled(
            editing and geometry is not None and len(geometry.points) >= 3
        )
        self.pass_viewer.set_passes(
            self.editor_state.local_passes,
            pending=editing and self.editor_state.pending_local_pass() is not None,
            selected_local=self._selected_pass_index,
        )
        self._sync_local_overlay_controls()

    def _sync_local_overlay_controls(self) -> None:
        has_selection = self._display_lasso_geometry() is not None
        self.protected_overlay_checkbox.setEnabled(has_selection)
        self.protected_overlay_combo.setEnabled(
            has_selection and self.protected_overlay_checkbox.isChecked()
        )

    def _begin_local_edit(self) -> None:
        if self._apply_in_progress:
            return
        self.editor_state.begin_local_edit()
        self._selected_pass_index = None
        self.preview_canvas.begin_lasso()
        self.preview_canvas.set_lasso_geometry(self.editor_state.active_lasso)
        self._sync_from_state()
        self._schedule_edit_preview()

    def _on_lasso_changed(self, geometry: LassoGeometry) -> None:
        if not self.editor_state.editing_local or self._restoring:
            return
        self.editor_state.active_lasso = geometry
        self._sync_from_state()
        self._schedule_edit_preview()

    def _finish_local_lasso(self) -> None:
        if not self.editor_state.editing_local:
            return
        geometry = self.preview_canvas.finish_lasso()
        if geometry is not None:
            self.editor_state.active_lasso = geometry
        self._sync_from_state()
        self._schedule_edit_preview()

    def _clear_local_lasso(self) -> None:
        if not self.editor_state.editing_local:
            return
        self.preview_canvas.clear_lasso()
        self.editor_state.active_lasso = self.preview_canvas.lasso_geometry
        self._sync_from_state()
        self._schedule_edit_preview()

    def _invert_local_lasso(self) -> None:
        if not self.editor_state.editing_local:
            return
        self.editor_state.invert_lasso()
        self.preview_canvas.set_lasso_geometry(self.editor_state.active_lasso)
        self._sync_from_state()
        self._schedule_edit_preview()

    def _on_feather_changed(self, value: int) -> None:
        if self._restoring or not self.editor_state.editing_local:
            return
        self.editor_state.set_lasso_feather(value)
        self.preview_canvas.set_lasso_geometry(self.editor_state.active_lasso)
        self._update_local_status()
        self._schedule_edit_preview()

    def _commit_local_edit(self) -> None:
        if self.editor_state.editing_local:
            self._finish_local_lasso()
        if not self.editor_state.commit_local_edit():
            self._status().showMessage(
                "Commit requires a valid lasso and a non-zero local effect"
            )
            self._update_local_status()
            return
        self.preview_canvas.set_edit_mode(False)
        self.preview_canvas.set_lasso_geometry(None)
        self._selected_pass_index = len(self.editor_state.local_passes) - 1
        self._sync_from_state()
        self._schedule_edit_preview()

    def _cancel_local_edit(self) -> None:
        self.editor_state.cancel_local_edit()
        self.preview_canvas.set_edit_mode(False)
        self.preview_canvas.set_lasso_geometry(None)
        self._selected_pass_index = None
        self._sync_from_state()
        self._schedule_edit_preview()

    def _delete_local_pass(self, index: int) -> None:
        if self.editor_state.delete_local_pass(index):
            if self._selected_pass_index is not None:
                self._selected_pass_index = min(
                    self._selected_pass_index, len(self.editor_state.local_passes) - 1
                )
                if self._selected_pass_index < 0:
                    self._selected_pass_index = None
            self._sync_from_state()
            self._schedule_edit_preview()

    def _clear_local_passes(self) -> None:
        self.editor_state.clear_local_passes()
        self._selected_pass_index = None
        self._sync_from_state()
        self._schedule_edit_preview()

    def _select_pass(self, index: int) -> None:
        self._selected_pass_index = index if index >= 0 else None
        if (
            self._selected_pass_index is not None
            and not self.editor_state.editing_local
            and self._selected_pass_index < len(self.editor_state.local_passes)
        ):
            self.preview_canvas.set_lasso_geometry(
                self.editor_state.local_passes[self._selected_pass_index].lasso
            )
        elif not self.editor_state.editing_local:
            self.preview_canvas.set_lasso_geometry(None)
        if self._working_result is not None and self._working_preview_state is not None:
            self._diagnostic_pixmaps = self._build_diagnostic_pixmaps(
                self._working_result, self._working_preview_state.source_region
            )
        self._sync_local_overlay_controls()
        self._refresh_preview_display()

    def _reset_controls(self) -> None:
        self.editor_state.reset_recipe()
        self._selected_pass_index = None
        self.preview_canvas.set_edit_mode(False)
        self.preview_canvas.set_lasso_geometry(None)
        self.before_after_button.setChecked(False)
        self._sync_from_state()
        self._schedule_edit_preview()

    def _save_recipe(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(
            self, "Save ACE recipe", "ace-recipe.json", "JSON files (*.json)"
        )
        if filename:
            try:
                save_recipe(self._current_recipe(), filename)
            except (OSError, ValueError) as error:
                self._status().showMessage(f"Recipe failed: {error}")
            else:
                self._status().showMessage(f"Saved recipe {filename}")

    def _load_recipe(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self, "Load ACE recipe", "", "JSON files (*.json)"
        )
        if not filename:
            return
        try:
            recipe = load_recipe(filename)
        except RecipeFormatError as error:
            self._status().showMessage(f"Recipe failed: {error}")
            return
        self._restore_recipe(recipe)

    def _restore_recipe(self, recipe: ProcessingRecipe) -> None:
        """Restore every editable recipe value and schedule one preview."""

        self._restoring = True
        try:
            self.editor_state.load_recipe(recipe)
            self._show_before = False
            self.editor_state.show_before = False
            self.before_after_button.setChecked(False)
            self.preview_canvas.set_edit_mode(False)
            self.preview_canvas.set_lasso_geometry(None)
            self._selected_pass_index = None
            self._sync_from_state()
        finally:
            self._restoring = False
        self._mark_preview_pending()
        self._preview_timer.start()

    def _apply_new_result(self) -> None:
        if self._apply_in_progress:
            return
        filename, _ = QFileDialog.getSaveFileName(
            self,
            "Save ACE result",
            "ace-result.fits",
            "FITS files (*.fits *.fit *.fts);;All files (*)",
        )
        if not filename:
            return
        if not filename.lower().endswith((".fit", ".fits", ".fts")):
            filename += ".fits"
        self._start_apply(filename=filename, close_after_apply=False)

    def _apply_current_image(self) -> None:
        if self._apply_in_progress:
            return
        self._start_apply(filename=None, close_after_apply=True)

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

    def _start_apply(self, *, filename: str | None, close_after_apply: bool) -> None:
        recipe = self._current_recipe()
        self._apply_in_progress = True
        self._apply_host_write_started = False
        self._apply_token = CancellationToken()
        self._close_after_apply = close_after_apply
        self._set_apply_controls_enabled(False)
        self._set_busy(True)
        self._status().showMessage("Rendering final result at full resolution…")
        try:
            future = self._coordinator.submit_apply(
                lambda: self._run_apply(
                    recipe,
                    filename,
                    close_after_apply,
                    self._apply_token,  # type: ignore[arg-type]
                )
            )
        except RuntimeError as error:
            self._show_apply_error(error)
            return
        future.add_done_callback(self._finish_apply)

    def _finish_apply(self, future: Any) -> None:
        try:
            result = future.result()
        except BaseException as error:
            self.apply_failed.emit(error)
        else:
            self.apply_ready.emit(result)

    def _show_apply_result(self, path: Any) -> None:
        close_after_apply = self._close_after_apply
        self._close_after_apply = False
        self._apply_token = None
        self._set_apply_controls_enabled(True)
        if close_after_apply:
            self._status().showMessage("Applied settings to the active image")
            self.close()
            return
        self._status().showMessage(f"Saved {path}")

    def _show_apply_progress(self, stage: Any) -> None:
        if str(stage) in {"saving", "applying"}:
            self._apply_host_write_started = True
        messages = {
            "rendering": "Rendering final result at full resolution…",
            "saving": "Writing FITS file…",
            "applying": "Applying result to the active image…",
        }
        self._set_busy(True)
        self._status().showMessage(messages.get(str(stage), "Applying recipe…"))

    def _show_apply_error(self, error: BaseException) -> None:
        cancelled = isinstance(error, ProcessingCancelled)
        self._close_after_apply = False
        self._apply_token = None
        self._set_apply_controls_enabled(True)
        self._status().showMessage(
            "Apply cancelled" if cancelled else f"Apply failed: {error}"
        )

    def _set_apply_controls_enabled(self, enabled: bool) -> None:
        self._apply_in_progress = not enabled
        for widget in (
            self.reset_button,
            self.preview_button,
            self.before_after_button,
            self.close_button,
            self.apply_current_button,
            self.save_new_button,
            self.apply_target_button,
        ):
            widget.setEnabled(enabled)
        self._set_busy(not enabled)

    def _cancel_current_operation(self) -> None:
        if self._apply_in_progress:
            if self._apply_host_write_started:
                self._status().showMessage(
                    "The result is already being written; cancellation is unavailable"
                )
                return
            if self._apply_token is not None:
                self._apply_token.cancel()
            self._status().showMessage("Cancelling final render…")
            return
        self._coordinator.cancel()
        self._latest_preview_request_id += 1
        self._set_busy(False)
        self._status().showMessage("Preview cancelled")

    def _status(self) -> QStatusBar:
        return self._status_bar

    def _session_text(self) -> str:
        height, width, channels = self.source.rgb.shape
        return (
            f"Loaded | {self.source.identity.view_id} | {width} × {height} "
            f"| RGB{channels}"
        )

    def _show_about(self) -> None:
        QMessageBox.information(
            self,
            "About ACE for Siril",
            (
                "Astro Contrast Enhancer for Siril\n"
                f"Port version {__version_label__}\n"
                f"ACE algorithm reference {ACE_REFERENCE_VERSION}\n\n"
                "An independent, unofficial Siril interface for ACE.\n"
                "Manually tested with Siril 1.4.4 on macOS.\n\n"
                "Quantitative PixInsight parity is not claimed."
            ),
        )

    def closeEvent(self, event: QCloseEvent | None) -> None:
        if self._apply_in_progress:
            if event is not None:
                event.ignore()
            self._status().showMessage("Apply is still in progress…")
            return
        self._preview_timer.stop()
        self._coordinator.close(wait=True)
        if event is not None:
            event.accept()


def run_window(adapter: SirilAdapter, source: SourceSnapshot) -> int:
    """Show the window while respecting an existing QApplication owner."""

    application = QApplication.instance() or QApplication([])
    window = AceWindow(adapter, source)
    window.show()
    return application.exec()


__all__ = ["AceWindow", "PREVIEW_TABS", "run_window"]
