"""Preview viewport, source-coordinate transforms, and lasso overlays."""

from __future__ import annotations

import math
from typing import Any

from PyQt6.QtCore import QPointF, QRect, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from PyQt6.QtWidgets import QWidget

from ..core.lasso import finalize_points, point_in_polygon
from ..models import LassoGeometry, LassoPoint
from .theme import ACE_GOLD, ACE_GOLD_BRIGHT


class PreviewCanvas(QWidget):
    """A source-aware preview that can switch between pan and lasso editing."""

    zoom_changed = pyqtSignal(float)
    view_changed = pyqtSignal()
    source_position_changed = pyqtSignal(object)
    lasso_changed = pyqtSignal(object)
    lasso_finished = pyqtSignal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._source_width = 1
        self._source_height = 1
        self._frame_region = (0, 0, 1, 1)
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._drag_origin: QPointF | None = None
        self._pan_at_drag = (0.0, 0.0)
        self._edit_mode = False
        self._drawing = False
        self._moving_lasso = False
        self._click_lasso_mode = False
        self._moved_during_press = False
        self._press_source: LassoPoint | None = None
        self._move_origin_source: LassoPoint | None = None
        self._lasso_at_move: tuple[LassoPoint, ...] = ()
        self._drawing_points: list[LassoPoint] = []
        self._lasso_geometry: LassoGeometry | None = None
        self._overlay_pixmap: QPixmap | None = None
        self._overlay_region = (0, 0, 1, 1)
        self._overlay_opacity = 0.45
        self.setMinimumSize(400, 300)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    @property
    def zoom_factor(self) -> float:
        """Return zoom relative to the current fit-to-window scale."""

        return self._zoom

    @property
    def pan_offset(self) -> tuple[float, float]:
        """Return the display-only pan offset in viewport pixels."""

        return self._pan_x, self._pan_y

    @property
    def pixmap(self) -> QPixmap | None:
        return self._pixmap

    @property
    def zoom_percent(self) -> float:
        """Return source pixels per display pixel as a percentage."""

        return self._display_scale() * 100.0

    @property
    def edit_mode(self) -> bool:
        return self._edit_mode

    @property
    def lasso_geometry(self) -> LassoGeometry | None:
        return self._lasso_geometry

    def set_source_size(self, width: int, height: int) -> None:
        self._source_width = max(1, int(width))
        self._source_height = max(1, int(height))
        self._frame_region = self._full_region()
        self._clamp_pan()
        self.update()

    def set_pixmap(self, pixmap: QPixmap) -> None:
        """Replace the image and reset the view; retained for direct callers."""

        self.set_source_size(pixmap.width(), pixmap.height())
        self._pixmap = pixmap
        self.set_frame(pixmap, self._full_region())
        self.reset_view(emit_view=False)

    def set_frame(
        self, pixmap: QPixmap, source_region: tuple[int, int, int, int]
    ) -> None:
        """Display a rendered source region without changing the current view."""

        self._pixmap = pixmap
        self._frame_region = source_region
        self._clamp_pan()
        self.update()

    def clear_frame(self) -> None:
        """Remove a stale frame while a newer preview is being rendered."""

        self._pixmap = None
        self.update()

    def set_overlay_pixmap(
        self,
        pixmap: QPixmap | None,
        source_region: tuple[int, int, int, int] | None = None,
        *,
        opacity: float = 0.45,
    ) -> None:
        """Paint a transparent diagnostic map over the current preview frame."""

        self._overlay_pixmap = pixmap
        self._overlay_region = source_region or self._frame_region
        self._overlay_opacity = min(1.0, max(0.0, float(opacity)))
        self.update()

    def reset_view(self, *, emit_view: bool = True) -> None:
        self._zoom = 1.0
        self._pan_x = 0.0
        self._pan_y = 0.0
        self._clamp_pan()
        self.update()
        self.zoom_changed.emit(self._zoom)
        if emit_view:
            self.view_changed.emit()

    def zoom_in(self) -> None:
        self.set_zoom(self._zoom * 1.25)

    def zoom_out(self) -> None:
        self.set_zoom(self._zoom / 1.25)

    def set_zoom(self, zoom: float, anchor: QPointF | None = None) -> None:
        """Set source-aware zoom and request a new visible-region preview."""

        bounded = min(self._max_zoom(), max(0.25, float(zoom)))
        if anchor is None:
            anchor = QPointF(self.rect().center())
        old_scale = self._display_scale()
        center = QPointF(self.rect().center())
        if self._pixmap is not None and old_scale > 0:
            image_x = (anchor.x() - center.x() - self._pan_x) / old_scale
            image_y = (anchor.y() - center.y() - self._pan_y) / old_scale
        else:
            image_x = image_y = 0.0
        self._zoom = bounded
        new_scale = self._display_scale()
        self._pan_x = anchor.x() - center.x() - image_x * new_scale
        self._pan_y = anchor.y() - center.y() - image_y * new_scale
        self._clamp_pan()
        self.update()
        self.zoom_changed.emit(self._zoom)
        self.view_changed.emit()

    def set_edit_mode(self, enabled: bool) -> None:
        self._edit_mode = bool(enabled)
        self._drawing = False
        self._moving_lasso = False
        self._click_lasso_mode = False
        self._moved_during_press = False
        self._press_source = None
        self._move_origin_source = None
        self._lasso_at_move = ()
        self._drawing_points.clear()
        self.setCursor(
            Qt.CursorShape.CrossCursor
            if self._edit_mode
            else Qt.CursorShape.OpenHandCursor
        )
        self.update()

    def begin_lasso(self) -> None:
        """Start a fresh polygon while retaining the current feather setting."""

        feather = self._lasso_geometry.feather if self._lasso_geometry else 75.0
        self._lasso_geometry = LassoGeometry(feather=feather)
        self._drawing_points.clear()
        self.set_edit_mode(True)
        self._click_lasso_mode = True
        self.lasso_changed.emit(self._lasso_geometry)
        self.update()

    def set_lasso_geometry(self, geometry: LassoGeometry | None) -> None:
        self._lasso_geometry = geometry
        self._drawing_points = list(geometry.points) if geometry is not None else []
        self.update()

    def finish_lasso(self) -> LassoGeometry | None:
        """Finalize the current drawing using the same cleanup as the engine."""

        points = tuple(self._drawing_points)
        if len(points) >= 3:
            cleaned = finalize_points(points)
            feather = self._lasso_geometry.feather if self._lasso_geometry else 75.0
            inverted = self._lasso_geometry.inverted if self._lasso_geometry else False
            self._lasso_geometry = LassoGeometry(
                points=cleaned, feather=feather, inverted=inverted
            )
            self._drawing_points = list(cleaned)
            self._drawing = False
            self._click_lasso_mode = False
            self.lasso_changed.emit(self._lasso_geometry)
            self.lasso_finished.emit(self._lasso_geometry)
            self.update()
            return self._lasso_geometry
        self.lasso_changed.emit(self._lasso_geometry or LassoGeometry())
        return self._lasso_geometry

    def clear_lasso(self) -> None:
        feather = self._lasso_geometry.feather if self._lasso_geometry else 75.0
        inverted = self._lasso_geometry.inverted if self._lasso_geometry else False
        self._drawing_points.clear()
        self._click_lasso_mode = self._edit_mode
        self._lasso_geometry = LassoGeometry(feather=feather, inverted=inverted)
        self.lasso_changed.emit(self._lasso_geometry)
        self.update()

    def _full_region(self) -> tuple[int, int, int, int]:
        return 0, 0, self._source_width, self._source_height

    def _max_zoom(self) -> float:
        return max(8.0, 1.0 / max(self._fit_scale(), 1.0e-6))

    def _fit_scale(self) -> float:
        width = max(1, self.width() - 8)
        height = max(1, self.height() - 8)
        return min(width / self._source_width, height / self._source_height)

    def _display_scale(self) -> float:
        return self._fit_scale() * self._zoom

    def _clamp_pan(self) -> None:
        scale = self._display_scale()
        max_x = max(0.0, (self._source_width * scale - self.width()) / 2.0)
        max_y = max(0.0, (self._source_height * scale - self.height()) / 2.0)
        self._pan_x = min(max_x, max(-max_x, self._pan_x))
        self._pan_y = min(max_y, max(-max_y, self._pan_y))

    def source_region(self) -> tuple[int, int, int, int]:
        """Return the source pixels currently visible in the viewport."""

        scale = max(self._display_scale(), 1.0e-6)
        if self._zoom <= 1.0:
            return self._full_region()
        visible_width = self.width() / scale
        visible_height = self.height() / scale
        if (
            visible_width >= self._source_width
            and visible_height >= self._source_height
        ):
            return self._full_region()
        center_x = self._source_width / 2.0 - self._pan_x / scale
        center_y = self._source_height / 2.0 - self._pan_y / scale
        width = max(1, min(self._source_width, round(visible_width)))
        height = max(1, min(self._source_height, round(visible_height)))
        x = min(
            self._source_width - width,
            max(0, round(center_x - width / 2.0)),
        )
        y = min(
            self._source_height - height,
            max(0, round(center_y - height / 2.0)),
        )
        return x, y, width, height

    def source_to_view(self, point: LassoPoint) -> QPointF:
        """Map an image-space point into the current viewport."""

        target = self._target_rect()
        scale = max(self._display_scale(), 1.0e-6)
        frame_x, frame_y, _, _ = self._frame_region
        return QPointF(
            target.left() + (point.x - frame_x) * scale,
            target.top() + (point.y - frame_y) * scale,
        )

    def view_to_source(self, point: QPointF) -> LassoPoint | None:
        """Map a viewport point into source coordinates when it hits the frame."""

        target = self._target_rect()
        scale = max(self._display_scale(), 1.0e-6)
        if target.isNull() or not target.adjusted(-2, -2, 2, 2).contains(
            point.toPoint()
        ):
            return None
        frame_x, frame_y, _, _ = self._frame_region
        x = frame_x + (point.x() - target.left()) / scale
        y = frame_y + (point.y() - target.top()) / scale
        return LassoPoint(
            min(self._source_width, max(0.0, x)),
            min(self._source_height, max(0.0, y)),
        )

    def _target_rect_for(
        self, source_region: tuple[int, int, int, int], pixmap: QPixmap | None
    ) -> QRect:
        if pixmap is None or pixmap.isNull():
            return QRect()
        scale = self._display_scale()
        frame_x, frame_y, frame_width, frame_height = source_region
        width = max(1, round(frame_width * scale))
        height = max(1, round(frame_height * scale))
        center_x = (
            self.width() / 2.0
            + (frame_x + frame_width / 2.0 - self._source_width / 2.0) * scale
            + self._pan_x
        )
        center_y = (
            self.height() / 2.0
            + (frame_y + frame_height / 2.0 - self._source_height / 2.0) * scale
            + self._pan_y
        )
        return QRect(
            round(center_x - width / 2.0),
            round(center_y - height / 2.0),
            width,
            height,
        )

    def _target_rect(self) -> QRect:
        return self._target_rect_for(self._frame_region, self._pixmap)

    def paintEvent(self, event: Any) -> None:
        del event
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#252525"))
        if self._pixmap is None or self._pixmap.isNull():
            painter.setPen(QColor("#b8b8b8"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Preview pending…",
            )
        else:
            painter.setRenderHint(
                QPainter.RenderHint.SmoothPixmapTransform,
                True,
            )
            painter.drawPixmap(self._target_rect(), self._pixmap)
            if self._overlay_pixmap is not None:
                painter.setOpacity(self._overlay_opacity)
                painter.drawPixmap(
                    self._target_rect_for(self._overlay_region, self._overlay_pixmap),
                    self._overlay_pixmap,
                )
                painter.setOpacity(1.0)
        self._paint_lasso(painter)
        painter.end()

    def _paint_lasso(self, painter: QPainter) -> None:
        geometry = self._lasso_geometry
        points = tuple(self._drawing_points)
        if geometry is not None and len(geometry.points) >= 3:
            points = geometry.points
        elif len(points) < 2:
            return
        mapped = [self.source_to_view(point) for point in points]
        polygon = QPolygonF(mapped)
        path = QPainterPath()
        path.addPolygon(polygon)
        path.closeSubpath()
        boundary = QColor(ACE_GOLD_BRIGHT)
        boundary.setAlpha(230)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(boundary, 1.5, Qt.PenStyle.SolidLine))
        painter.drawPath(path)
        if geometry is not None and geometry.feather > 0:
            feather = QColor(ACE_GOLD)
            feather.setAlpha(80)
            feather_pen = QPen(feather)
            feather_pen.setWidthF(
                max(1.0, min(80.0, geometry.feather * self._display_scale() * 2.0))
            )
            painter.setPen(feather_pen)
            painter.drawPath(path)
        if self._drawing:
            vertex = QColor("#ffffff")
            painter.setPen(QPen(vertex, 2))
            for point in mapped:
                painter.drawEllipse(point, 2.0, 2.0)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        self._clamp_pan()
        self.update()
        self.zoom_changed.emit(self._zoom)
        if self._pixmap is not None:
            self.view_changed.emit()

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        source_point = self.view_to_source(event.position())
        if (
            self._edit_mode
            and event.button() == Qt.MouseButton.LeftButton
            and source_point is not None
        ):
            geometry = self._lasso_geometry
            if (
                not self._click_lasso_mode
                and geometry is not None
                and geometry.is_valid
                and point_in_polygon(source_point.x, source_point.y, geometry.points)
            ):
                self._moving_lasso = True
                self._move_origin_source = source_point
                self._lasso_at_move = geometry.points
                event.accept()
                return
            if self._click_lasso_mode:
                self._drawing = True
                self._moved_during_press = False
                self._press_source = source_point
                self._drawing_points.append(source_point)
                self.setCursor(Qt.CursorShape.CrossCursor)
                event.accept()
                return
            self._drawing = True
            self._moved_during_press = False
            self._press_source = source_point
            if 0 < len(self._drawing_points) < 3:
                self._drawing_points.append(source_point)
            else:
                self._drawing_points = [source_point]
            self.setCursor(Qt.CursorShape.CrossCursor)
            event.accept()
            return
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._pixmap is not None
            and not self._edit_mode
        ):
            self._drag_origin = event.position()
            self._pan_at_drag = (self._pan_x, self._pan_y)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        source_point = self.view_to_source(event.position())
        if source_point is not None:
            self.source_position_changed.emit(source_point)
        if (
            self._edit_mode
            and self._moving_lasso
            and self._move_origin_source is not None
            and source_point is not None
        ):
            delta_x = source_point.x - self._move_origin_source.x
            delta_y = source_point.y - self._move_origin_source.y
            geometry = self._lasso_geometry or LassoGeometry()
            moved_points = tuple(
                LassoPoint(point.x + delta_x, point.y + delta_y)
                for point in self._lasso_at_move
            )
            self._lasso_geometry = LassoGeometry(
                points=moved_points,
                feather=geometry.feather,
                inverted=geometry.inverted,
            )
            self._drawing_points = list(moved_points)
            self.lasso_changed.emit(self._lasso_geometry)
            self.update()
            event.accept()
            return
        if (
            self._edit_mode
            and self._drawing
            and event.buttons() & Qt.MouseButton.LeftButton
            and source_point is not None
        ):
            if self._press_source is not None and (
                abs(source_point.x - self._press_source.x) > 2
                or abs(source_point.y - self._press_source.y) > 2
            ):
                self._moved_during_press = True
            if not self._drawing_points or (
                math.hypot(
                    source_point.x - self._drawing_points[-1].x,
                    source_point.y - self._drawing_points[-1].y,
                )
                >= 3.0
            ):
                self._drawing_points.append(source_point)
                geometry = self._lasso_geometry or LassoGeometry()
                self._lasso_geometry = LassoGeometry(
                    points=tuple(self._drawing_points),
                    feather=geometry.feather,
                    inverted=geometry.inverted,
                )
                self.lasso_changed.emit(self._lasso_geometry)
                self.update()
            event.accept()
            return
        if (
            self._drag_origin is not None
            and event.buttons() & Qt.MouseButton.LeftButton
            and not self._edit_mode
        ):
            delta = event.position() - self._drag_origin
            self._pan_x = self._pan_at_drag[0] + delta.x()
            self._pan_y = self._pan_at_drag[1] + delta.y()
            self._clamp_pan()
            self.update()
            self.view_changed.emit()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        if (
            self._edit_mode
            and self._moving_lasso
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._moving_lasso = False
            self._move_origin_source = None
            self._lasso_at_move = ()
            event.accept()
            return
        if (
            self._edit_mode
            and event.button() == Qt.MouseButton.LeftButton
            and self._drawing
        ):
            source_point = self.view_to_source(event.position())
            if source_point is not None and (
                not self._drawing_points
                or math.hypot(
                    source_point.x - self._drawing_points[-1].x,
                    source_point.y - self._drawing_points[-1].y,
                )
                >= 3.0
            ):
                self._drawing_points.append(source_point)
            moved = self._moved_during_press
            self._drawing = False
            self._press_source = None
            if moved and len(self._drawing_points) >= 3:
                self._click_lasso_mode = False
                self.finish_lasso()
            else:
                geometry = self._lasso_geometry or LassoGeometry()
                self._lasso_geometry = LassoGeometry(
                    points=tuple(self._drawing_points),
                    feather=geometry.feather,
                    inverted=geometry.inverted,
                )
                self.lasso_changed.emit(self._lasso_geometry)
                self.update()
            event.accept()
            return
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._drag_origin is not None
        ):
            self._drag_origin = None
            self.setCursor(
                Qt.CursorShape.CrossCursor
                if self._edit_mode
                else Qt.CursorShape.OpenHandCursor
            )
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event: Any) -> None:
        if self._edit_mode:
            super().wheelEvent(event)
            return
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta:
            self.set_zoom(self._zoom * (1.25 ** (delta / 120.0)), event.position())
            event.accept()
            return
        super().wheelEvent(event)


__all__ = ["PreviewCanvas"]
