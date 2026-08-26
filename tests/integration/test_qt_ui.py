from __future__ import annotations

import os
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest

pytest.importorskip("PyQt6")

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QLabel,
    QMessageBox,
    QScrollArea,
    QScrollBar,
    QSizePolicy,
    QSlider,
    QSplitter,
)

import ace_siril.qt_ui as qt_ui
from ace_siril.models import (
    AdvancedParameters,
    EffectParameters,
    LassoGeometry,
    LassoPoint,
    LocalPass,
    ProcessingRecipe,
    ProtectionParameters,
)
from ace_siril.qt_ui import AceWindow, _PreviewCanvas
from ace_siril.siril_adapter import FakeSirilHost, SirilAdapter
from ace_siril.workflow import PreviewDisplayState, PreviewRequest
from tests.fixtures.synthetic import gradient_scene


def test_qt_window_binds_controls_and_shuts_down_worker() -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window.show()
    application.processEvents()

    assert window.texture_slider.minimum() == -100
    assert window.clarity_slider.maximum() == 150
    assert window.dehaze_slider.minimum() == -100
    assert window.texture_slider.tickPosition() == QSlider.TickPosition.TicksBelow
    assert window.texture_slider.tickInterval() == 25
    assert window.clarity_slider.tickInterval() == 25
    assert window.dehaze_slider.tickInterval() == 25
    assert window.texture_slider.minimumHeight() >= 26
    assert window.texture_slider.width() > window.texture_input.width()
    assert window.reset_button.text() == "Reset"
    assert window.advanced_panel.header_layout.indexOf(window.reset_button) == 0
    assert (
        window.advanced_panel.header_layout.indexOf(window.advanced_panel.toggle_button)
        == 1
    )
    assert window.advanced_panel.toggle_button.text() == "Advanced settings  ▶"
    assert window.reset_button.height() == window.advanced_panel.toggle_button.height()
    assert window.cancel_button.text() == "Cancel preview"
    window._set_busy(False)
    assert window.cancel_button.isVisible()
    assert not window.cancel_button.isEnabled()
    assert not hasattr(window, "target_combo")
    assert not hasattr(window, "dimensions_label")
    assert any(label.text() == "Mode:" for label in window.findChildren(QLabel))
    assert not any(label.text() == "Input:" for label in window.findChildren(QLabel))
    assert window.texture_control.reset_button.property("role") == "reset"
    assert window.pass_viewer.list_widget.minimumHeight() == 150
    assert window.pass_viewer.list_widget.maximumHeight() == 150
    splitter = window.findChild(QSplitter)
    assert splitter is not None
    left_sidebar = splitter.widget(0)
    assert isinstance(left_sidebar, QScrollArea)
    left_sidebar_width = left_sidebar.width()
    enhancement_width = window.enhancement_panel.width()
    texture_control_width = window.texture_control.width()
    overlay_scrollbar = left_sidebar.findChild(QScrollBar, "aceOverlayScrollBar")
    assert overlay_scrollbar is not None
    assert not overlay_scrollbar.isVisible()
    window.advanced_panel.toggle_button.click()
    application.processEvents()
    assert window.advanced_panel.toggle_button.text() == "Advanced settings  ▼"
    assert window.reset_button.height() == window.advanced_panel.toggle_button.height()
    assert left_sidebar.width() == left_sidebar_width
    assert window.enhancement_panel.width() == enhancement_width
    assert window.texture_control.width() == texture_control_width
    assert window.advanced_panel.width() <= left_sidebar.width()
    assert window.advanced_panel.body.width() <= left_sidebar.width()
    assert overlay_scrollbar.isVisible()
    assert overlay_scrollbar.maximum() == left_sidebar.verticalScrollBar().maximum()
    overlay_scrollbar.setValue(overlay_scrollbar.maximum())
    application.processEvents()
    assert left_sidebar.verticalScrollBar().value() == overlay_scrollbar.maximum()
    local_status_rect = window.local_status_label.rect()
    local_status_rect.moveTopLeft(
        window.local_status_label.mapTo(left_sidebar.viewport(), QPoint(0, 0))
    )
    assert local_status_rect.intersects(left_sidebar.viewport().rect())
    left_sidebar.verticalScrollBar().setValue(0)
    application.processEvents()
    assert overlay_scrollbar.value() == 0
    window.advanced_panel.toggle_button.click()
    assert window.advanced_panel.toggle_button.text() == "Advanced settings  ▶"
    assert window.close_button.text() == "Close"
    assert window.apply_current_button.text() == "Apply"
    assert window.apply_current_button.x() > window.close_button.x()
    assert window.apply_current_button.y() > window.preview_canvas.y()
    assert not hasattr(window, "texture_mode")
    assert not hasattr(window, "clarity_mode")
    assert not hasattr(window, "dehaze_mode")
    assert window.before_after_button.text() == "Before"
    window.texture_slider.setValue(42)
    assert window.texture_input.value() == 42
    window.texture_input.setValue(-17)
    assert window.texture_slider.value() == -17
    window._set_busy(True)
    application.processEvents()
    assert window._progress_bar.isVisible()
    assert window.cancel_button.isVisible()
    assert window.cancel_button.isEnabled()
    assert window.cancel_button.text() == "Cancel preview"
    assert window.preview_tabs.x() < window.cancel_button.x()
    assert window.cancel_button.geometry().right() < window.preview_button.x()
    right_sidebar = splitter.widget(2)
    assert isinstance(right_sidebar, QScrollArea)
    assert right_sidebar.width() == 245
    assert right_sidebar.verticalScrollBar().maximum() == 0
    assert 'QToolButton[role="reset"]' in window.styleSheet()
    assert "QSpinBox::up-button" in window.styleSheet()
    window._set_busy(False)
    assert not window._progress_bar.isVisible()
    assert "#303030" in window.styleSheet()
    window.close()
    application.processEvents()


def test_header_shows_reference_and_original_author_link() -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window.show()
    application.processEvents()

    labels = window.findChildren(QLabel)
    assert window.findChild(QLabel, "aceLogo") is None
    title = next(label for label in labels if label.text() == "Astro Contrast Enhancer")
    title_metadata = next(
        label for label in labels if label.text().startswith("  •  ACE for Siril")
    )
    subtitle = next(
        label
        for label in labels
        if label.text().startswith("Multi-scale local contrast")
    )
    header = title.parentWidget().parentWidget()
    assert header is not None
    assert header.minimumHeight() == 48
    assert (
        title.mapTo(header, QPoint(0, 0)).x()
        == subtitle.mapTo(header, QPoint(0, 0)).x()
    )

    assert title_metadata.text().startswith(
        "  •  ACE for Siril 0.1.0-alpha.2  •  Port by Bryan Duke  •  "
    )
    assert 'href="https://acceleroto.com"' in title_metadata.text()
    assert 'style="color: #f0cf63;">acceleroto.com' in title_metadata.text()
    assert title_metadata.openExternalLinks()
    assert (
        title_metadata.textInteractionFlags()
        & Qt.TextInteractionFlag.LinksAccessibleByMouse
    )
    assert "ACE reference 0.9.600" in title_metadata.text()
    assert "font-size: 16px" in title.styleSheet()
    assert title.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Maximum
    assert title_metadata.property("role") == "muted"
    assert title_metadata.sizePolicy().horizontalPolicy() == QSizePolicy.Policy.Maximum
    assert title_metadata.font() == subtitle.font()
    assert subtitle.text().startswith(
        "Multi-scale local contrast for astrophotography  •  "
        "Original ACE project author: Patrick A. Cosgrove  •  "
    )
    assert 'href="https://cosgrovescosmos.com"' in subtitle.text()
    assert 'style="color: #f0cf63;">cosgrovescosmos.com' in subtitle.text()
    assert subtitle.openExternalLinks()
    assert (
        subtitle.textInteractionFlags() & Qt.TextInteractionFlag.LinksAccessibleByMouse
    )
    assert (
        subtitle.alignment() == Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
    )
    window.close()
    application.processEvents()


def test_about_dialog_identifies_port_and_reference_versions(monkeypatch) -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    window = AceWindow(adapter, adapter.load_snapshot())
    captured: dict[str, str] = {}

    def capture_information(parent, title, text):
        captured["title"] = title
        captured["text"] = text
        return QMessageBox.StandardButton.Ok

    monkeypatch.setattr(QMessageBox, "information", capture_information)
    window._show_about()

    assert captured["title"] == "About ACE for Siril"
    assert "Port version 0.1.0-alpha.2" in captured["text"]
    assert "ACE algorithm reference 0.9.600" in captured["text"]
    assert "Siril 1.4.4 on macOS" in captured["text"]
    assert "Quantitative PixInsight parity is not claimed." in captured["text"]
    window.close()
    application.processEvents()


def test_preview_display_state_rejects_a_queued_result_for_old_recipe(
    monkeypatch,
) -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    source = adapter.load_snapshot()
    window = AceWindow(adapter, source)
    window._coordinator.cancel()
    window._working_preview_state = None
    window._working_result = None
    window._current_preview_state = None
    requests: list[PreviewRequest] = []

    def request_preview(source_snapshot, recipe, source_region):
        request = PreviewRequest(
            len(requests) + 1,
            source_snapshot.fingerprint,
            recipe,
            source_region,
        )
        requests.append(request)
        return request

    monkeypatch.setattr(window._coordinator, "request_preview", request_preview)
    window.texture_slider.setValue(20)
    window._request_preview()
    window.texture_slider.setValue(80)
    window._request_preview()

    class Result:
        def __init__(self, value: float) -> None:
            self.rgb = np.full_like(source.rgb, value)
            self.elapsed_ms = 1.0

    window._show_preview(requests[0], Result(0.2))
    assert window._working_result is None
    window._show_preview(requests[1], Result(0.8))
    assert window._working_result.rgb[0, 0, 0] == pytest.approx(0.8)
    assert window._current_preview_state is not None
    assert (
        window._current_preview_state.content_key
        == PreviewDisplayState.from_request(requests[1]).content_key
    )
    window.close()
    application.processEvents()


def test_before_after_switches_display_without_requesting_a_render(
    monkeypatch,
) -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    source = adapter.load_snapshot()
    window = AceWindow(adapter, source)
    window._coordinator.cancel()
    recipe = ProcessingRecipe(params=EffectParameters(texture=20))
    request = PreviewRequest(99, source.fingerprint, recipe, (0, 0, 10, 8))
    window._latest_preview_request_id = request.request_id
    window._desired_preview_state = PreviewDisplayState.from_request(request)

    class Result:
        rgb = np.full_like(source.rgb, 0.8)
        elapsed_ms = 1.0

    window._show_preview(request, Result())
    calls: list[object] = []
    monkeypatch.setattr(
        window._coordinator,
        "request_preview",
        lambda *args, **kwargs: calls.append((args, kwargs)),
    )
    button_width = window.before_after_button.width()

    window.before_after_button.click()
    assert window._show_before
    assert window.before_after_button.text() == "After"
    assert window.before_after_button.width() == button_width
    assert window._current_preview_state is not None
    assert window._current_preview_state.show_before
    assert window.preview_canvas.pixmap is not None
    assert calls == []

    window.before_after_button.click()
    assert not window._show_before
    assert window.before_after_button.text() == "Before"
    assert window.before_after_button.width() == button_width
    assert window._current_preview_state is not None
    assert not window._current_preview_state.show_before
    assert calls == []
    window.close()
    application.processEvents()


def test_apply_button_targets_active_image_and_closes_after_success(
    monkeypatch,
) -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window.show()
    application.processEvents()
    captured: dict[str, object] = {}
    operations: list[object] = []

    class PendingFuture:
        def add_done_callback(self, callback) -> None:
            self.callback = callback

        def result(self) -> object:
            return object()

    future = PendingFuture()

    def submit_apply(operation):
        operations.append(operation)
        return future

    def fake_apply(*args, **kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(window._coordinator, "submit_apply", submit_apply)
    monkeypatch.setattr(qt_ui, "apply_recipe", fake_apply)

    window._apply_current_image()

    assert window._apply_in_progress
    assert window.cancel_button.text() == "Cancel apply"
    assert window.cancel_button.isVisible()
    assert window.cancel_button.isEnabled()
    assert not window.close_button.isEnabled()
    assert not window.apply_current_button.isEnabled()
    assert len(operations) == 1
    operations[0]()
    assert captured["apply_to_target"] is True
    assert captured["filename"] is None

    window._finish_apply(future)
    application.processEvents()
    assert not window.isVisible()


def test_preview_canvas_zooms_and_pans_without_replacing_the_pixmap() -> None:
    application = QApplication.instance() or QApplication([])
    canvas = _PreviewCanvas()
    canvas.resize(300, 200)
    canvas.show()
    application.processEvents()
    pixmap = QPixmap(400, 200)
    pixmap.fill()

    canvas.set_source_size(4000, 2000)
    canvas.set_frame(pixmap, (0, 0, 4000, 2000))
    assert canvas.pixmap is pixmap
    assert canvas.zoom_factor == 1.0
    assert canvas.pan_offset == (0.0, 0.0)
    assert canvas.source_region() == (0, 0, 4000, 2000)

    canvas.set_zoom(2.0)
    assert canvas.source_region()[2] < 4000
    press = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(150, 100),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(190, 100),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    release = QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        QPointF(190, 100),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    canvas.mousePressEvent(press)
    canvas.mouseMoveEvent(move)
    canvas.mouseReleaseEvent(release)

    assert canvas.pixmap is pixmap
    assert canvas.pan_offset[0] > 0
    assert canvas.source_region()[0] < 1000
    zoom_before_frame = canvas.zoom_factor
    pan_before_frame = canvas.pan_offset
    canvas.set_frame(QPixmap(400, 200), canvas.source_region())
    assert canvas.zoom_factor == zoom_before_frame
    assert canvas.pan_offset == pan_before_frame
    canvas.reset_view()
    assert canvas.zoom_factor == 1.0
    assert canvas.pan_offset == (0.0, 0.0)
    assert canvas.source_region() == (0, 0, 4000, 2000)
    fit_percent = canvas.zoom_percent
    canvas.set_zoom(100.0 / fit_percent)
    assert canvas.zoom_percent == pytest.approx(100.0, abs=0.1)
    canvas.close()


def test_preview_canvas_draws_click_lasso_and_preserves_source_coordinates() -> None:
    application = QApplication.instance() or QApplication([])
    canvas = _PreviewCanvas()
    canvas.resize(320, 220)
    canvas.show()
    application.processEvents()
    canvas.set_source_size(100, 100)
    canvas.set_frame(QPixmap(100, 100), (0, 0, 100, 100))
    canvas.begin_lasso()

    def click(x: float, y: float) -> None:
        position = canvas.source_to_view(LassoPoint(x, y))
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            position,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        release = QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            position,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        canvas.mousePressEvent(press)
        canvas.mouseReleaseEvent(release)

    for point in ((20, 20), (80, 20), (80, 80), (20, 80)):
        click(*point)
    geometry = canvas.finish_lasso()
    assert geometry is not None
    assert geometry.is_valid
    assert len(geometry.points) >= 4
    mapped = canvas.source_to_view(LassoPoint(50, 50))
    round_trip = canvas.view_to_source(mapped)
    assert round_trip is not None
    assert round_trip.x == pytest.approx(50, abs=1)
    assert round_trip.y == pytest.approx(50, abs=1)
    canvas.close()


def test_preview_zoom_controls_do_not_request_a_new_render() -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    window = AceWindow(adapter, adapter.load_snapshot())
    calls: list[object] = []
    window._coordinator.request_preview = lambda *args, **kwargs: calls.append(
        (args, kwargs)
    )

    window.zoom_in_button.click()
    assert window.preview_canvas.zoom_factor > 1.0
    assert not window.zoom_readout.text().startswith("Fit")
    window.zoom_fit_button.click()
    window.zoom_out_button.click()
    window.zoom_fit_button.click()
    application.processEvents()

    assert window.preview_canvas.zoom_factor == 1.0
    assert window.zoom_readout.text().startswith("Fit")
    assert calls == []
    window.close()
    application.processEvents()


def test_preview_footer_keeps_zoom_controls_stable_when_cursor_readout_changes() -> (
    None
):
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window._coordinator.cancel()
    window.show()
    application.processEvents()

    stable_widgets = (
        window.zoom_out_button,
        window.zoom_fit_button,
        window.zoom_one_button,
        window.zoom_in_button,
        window.zoom_readout,
    )

    def positions() -> tuple[tuple[int, int], ...]:
        return tuple(
            (
                widget.mapTo(window, QPoint(0, 0)).x(),
                widget.mapTo(window, QPoint(0, 0)).y(),
            )
            for widget in stable_widgets
        )

    initial_positions = positions()
    window._on_source_position_changed(LassoPoint(4, 8))
    application.processEvents()
    assert window.cursor_readout.isVisible()
    first_cursor_right = window.cursor_readout.mapTo(
        window, QPoint(window.cursor_readout.width(), 0)
    ).x()
    assert positions() == initial_positions

    window._on_source_position_changed(LassoPoint(4351, 936))
    application.processEvents()
    second_cursor_right = window.cursor_readout.mapTo(
        window, QPoint(window.cursor_readout.width(), 0)
    ).x()
    assert positions() == initial_positions
    assert first_cursor_right == second_cursor_right
    assert window.cursor_readout.text() == "x 4351  y 936"

    window.close()
    application.processEvents()


def test_ace_window_exposes_stock_style_controls_and_diagnostics() -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(8, 10)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window._coordinator.cancel()

    assert not hasattr(window, "protection_status_label")
    assert window.starless_radio.isChecked()
    assert window.star_protection_checkbox.isChecked()
    assert window.halo_protection_checkbox.isChecked()
    assert not window.star_protection_checkbox.isEnabled()
    assert not window.halo_protection_checkbox.isEnabled()
    assert window.background_protection_checkbox.isEnabled()
    assert window.dark_patch_checkbox.isEnabled()

    assert [
        window.preview_tabs.tabText(index)
        for index in range(window.preview_tabs.count())
    ] == ["Preview", "Texture", "Clarity", "Dehaze", "Delta", "Lasso", "Star", "Edit"]
    assert (
        window.texture_control.helper_label.text() == "Fine detail and crisp structure"
    )
    assert window.advanced_panel.field_widgets["texture_scale"].minimum() == 50.0
    assert not window.local_refine_button.isEnabled()
    assert not window.detail_loupe_button.isEnabled()
    assert not window.save_mask_button.isEnabled()
    assert not window.revert_button.isEnabled()
    assert "#d2ad3f" in window.styleSheet()

    window.stars_radio.click()
    assert window._current_recipe().protection.input_type == "stars"
    assert window.star_protection_checkbox.isEnabled()
    assert window.halo_protection_checkbox.isEnabled()
    window.starless_radio.click()
    assert window._current_recipe().protection.input_type == "starless"
    assert window.star_protection_checkbox.isChecked()
    assert window.halo_protection_checkbox.isChecked()
    assert not window.star_protection_checkbox.isEnabled()
    assert not window.halo_protection_checkbox.isEnabled()
    window.stars_radio.click()
    window.star_protection_checkbox.click()
    assert not window._current_recipe().protection.protect_stars
    assert window.star_protection_checkbox.isEnabled()
    assert not window.halo_protection_checkbox.isEnabled()
    assert window.halo_protection_checkbox.isChecked()
    window.starless_radio.click()
    assert window._current_recipe().protection.input_type == "starless"
    assert not window._current_recipe().protection.protect_stars
    assert window.star_protection_checkbox.isChecked() is False
    assert window.halo_protection_checkbox.isChecked()
    assert not window.star_protection_checkbox.isEnabled()
    assert not window.halo_protection_checkbox.isEnabled()

    window.close()
    application.processEvents()


def test_local_selection_commit_creates_pending_then_ordered_pass() -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(100, 120)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window._coordinator.cancel()
    window._begin_local_edit()
    geometry = LassoGeometry(
        points=(
            LassoPoint(10, 10),
            LassoPoint(90, 10),
            LassoPoint(90, 90),
            LassoPoint(10, 90),
        ),
        feather=20,
    )
    window.editor_state.active_lasso = geometry
    window.preview_canvas.set_lasso_geometry(geometry)
    window.clarity_slider.setValue(30)
    pending = window._current_recipe()
    assert len(pending.local_passes) == 1
    assert window.local_commit_button.isEnabled()

    window._commit_local_edit()
    assert len(window.editor_state.local_passes) == 1
    assert window._current_recipe().local_passes[0].params.clarity == 30
    assert "1 locals" in window.pass_viewer.count_label.text()
    assert window.protected_overlay_checkbox.isEnabled()

    window.close()
    application.processEvents()


def test_pass_viewer_scrolls_locally_without_growing_right_sidebar() -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(100, 120)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window._coordinator.cancel()
    window.show()
    application.processEvents()

    local_pass = LocalPass(
        params=EffectParameters(texture=100, clarity=150, dehaze=100),
        lasso=LassoGeometry(
            points=(
                LassoPoint(10, 10),
                LassoPoint(90, 10),
                LassoPoint(90, 90),
                LassoPoint(10, 90),
            )
        ),
    )
    window.pass_viewer.set_passes([local_pass] * 8)
    application.processEvents()

    splitter = window.findChild(QSplitter)
    assert splitter is not None
    right_sidebar = splitter.widget(2)
    assert isinstance(right_sidebar, QScrollArea)
    assert window.pass_viewer.list_widget.height() == 150
    assert window.pass_viewer.list_widget.verticalScrollBar().maximum() > 0
    assert window.pass_viewer.list_widget.horizontalScrollBar().maximum() == 0
    assert right_sidebar.verticalScrollBar().maximum() == 0
    overlay_scrollbar = right_sidebar.findChild(QScrollBar, "aceOverlayScrollBar")
    assert overlay_scrollbar is not None
    assert not overlay_scrollbar.isVisible()

    window.close()
    application.processEvents()


def test_ui_recipe_restore_binds_advanced_protection_and_local_passes() -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(100, 120)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window._coordinator.cancel()
    geometry = LassoGeometry(
        points=(
            LassoPoint(10, 10),
            LassoPoint(90, 10),
            LassoPoint(90, 90),
            LassoPoint(10, 90),
        ),
        feather=32,
    )
    recipe = ProcessingRecipe(
        params=EffectParameters(texture=18, clarity=-12, dehaze=7),
        advanced=AdvancedParameters(texture_scale=125, clarity_response="strong"),
        protection=ProtectionParameters(
            input_type="stars", protect_sky=False, prevent_dark=False
        ),
        local_passes=(
            LocalPass(
                params=EffectParameters(texture=-25),
                lasso=geometry,
            ),
        ),
    )

    window._restore_recipe(recipe)
    window._preview_timer.stop()
    assert window.texture_slider.value() == 18
    assert window.clarity_slider.value() == -12
    assert window.dehaze_slider.value() == 7
    assert window.advanced_panel.field_widgets["texture_scale"].value() == 125
    assert window.advanced_panel.values().clarity_response == "strong"
    assert window.stars_radio.isChecked()
    assert not window.background_protection_checkbox.isChecked()
    assert not window.dark_patch_checkbox.isChecked()
    assert window._current_recipe().local_passes == recipe.local_passes

    window.close()
    application.processEvents()


def test_protected_overlay_is_local_only_and_off_by_default() -> None:
    application = QApplication.instance() or QApplication([])
    adapter = SirilAdapter(FakeSirilHost(gradient_scene(100, 120)))
    window = AceWindow(adapter, adapter.load_snapshot())
    window._coordinator.cancel()
    window._working_result = SimpleNamespace(
        rgb=np.zeros((100, 120, 3), dtype=np.float32),
        allowed_weight=np.zeros((100, 120), dtype=np.float32),
    )

    assert not window.protected_overlay_checkbox.isChecked()
    assert not window.protected_overlay_checkbox.isEnabled()
    assert window._protection_overlay_pixmap() is None

    window._begin_local_edit()
    window.editor_state.active_lasso = LassoGeometry(
        points=(
            LassoPoint(10, 10),
            LassoPoint(90, 10),
            LassoPoint(90, 90),
            LassoPoint(10, 90),
        )
    )
    window._sync_from_state()
    assert window.protected_overlay_checkbox.isEnabled()
    window.protected_overlay_checkbox.setChecked(True)
    overlay = window._protection_overlay_pixmap()
    assert overlay is not None
    assert not overlay.isNull()

    window.close()
    application.processEvents()
