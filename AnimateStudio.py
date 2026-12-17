#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Animate Studio — полноценное десктопное приложение для 2D-анимации и векторной графики.

Один файл, PyQt6 + QGraphicsScene, Pillow + OpenCV/ImageIO для рендера/экспорта.

Возможности:
  * смешанный векторно-растровый холст: кисть (растровые мазки), перо Безье,
    прямоугольник, эллипс, линия, полигон, текст, заливка, ластик;
  * выделение, перемещение, поворот, неравномерное масштабирование и
    перетаскиваемая опорная точка (pivot);
  * слои: добавление, удаление, дублирование, порядок, видимость, блокировка,
    прозрачность;
  * таймлайн: кадры, ключевые и пустые ключевые кадры, Motion/Classic Tween,
    easing, FPS, калька (onion skinning), воспроизведение;
  * панель свойств, библиотека символов с drag-and-drop и импортом PNG;
  * экспорт MP4 (OpenCV, резервно ImageIO/FFmpeg), анимированного GIF и PNG-секвенции;
  * сохранение/загрузка проекта в JSON, undo/redo, тёмный профессиональный интерфейс.
"""

from __future__ import annotations

import base64
import copy
import functools
import io
import json
import math
import os
import sys
import traceback
import uuid
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    from PyQt6.QtCore import (
        QByteArray,
        QBuffer,
        QIODevice,
        QPoint,
        QPointF,
        QRect,
        QRectF,
        QSettings,
        QSignalBlocker,
        QSize,
        QTimer,
        Qt,
        pyqtSignal,
    )
    from PyQt6.QtGui import (
        QAction,
        QActionGroup,
        QBrush,
        QColor,
        QFont,
        QFontMetricsF,
        QIcon,
        QImage,
        QLinearGradient,
        QPalette,
        QPainter,
        QPainterPath,
        QPainterPathStroker,
        QPen,
        QPixmap,
        QPolygonF,
        QTransform,
    )
    from PyQt6.QtWidgets import (
        QAbstractItemView,
        QApplication,
        QCheckBox,
        QColorDialog,
        QComboBox,
        QDialog,
        QDockWidget,
        QDoubleSpinBox,
        QFileDialog,
        QFormLayout,
        QFrame,
        QGraphicsItem,
        QGraphicsPathItem,
        QGraphicsRectItem,
        QGraphicsScene,
        QGraphicsView,
        QGridLayout,
        QGroupBox,
        QHBoxLayout,
        QInputDialog,
        QLabel,
        QLineEdit,
        QListWidget,
        QListWidgetItem,
        QListView,
        QMainWindow,
        QMenu,
        QMessageBox,
        QProgressDialog,
        QPushButton,
        QRubberBand,
        QScrollArea,
        QSlider,
        QSpinBox,
        QStatusBar,
        QTabWidget,
        QTextBrowser,
        QToolBar,
        QToolButton,
        QVBoxLayout,
        QWidget,
    )
except ImportError as exc:  # pragma: no cover - зависит от окружения
    print(
        "Не найден PyQt6. Установите зависимости:\n"
        "  py -3.11 -m pip install PyQt6==6.6.1 PyQt6-Qt6==6.6.1\n"
        f"Ошибка импорта: {exc}",
        file=sys.stderr,
    )
    raise SystemExit(1)

try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover
    print("Не найден Pillow. Установите: py -3.11 -m pip install Pillow", file=sys.stderr)
    raise SystemExit(1)

try:
    import numpy as np
except Exception:  # pragma: no cover
    np = None

try:
    import cv2
except Exception:  # pragma: no cover
    cv2 = None

try:
    import imageio.v2 as imageio
except Exception:  # pragma: no cover
    try:
        import imageio  # type: ignore
    except Exception:
        imageio = None


APP_NAME = "Animate Studio"
APP_VERSION = "1.0.0"
PROJECT_FORMAT = "AnimateStudio/1.0"
SYMBOL_MIME = "application/x-animate-studio-symbol"
HEADER_W = 230
RULER_H = 30
ROW_H = 34
DEFAULT_FW = 18

MISSING_OPTIONAL: List[str] = []
if np is None:
    MISSING_OPTIONAL.append("numpy")
if cv2 is None:
    MISSING_OPTIONAL.append("opencv-python")
if imageio is None:
    MISSING_OPTIONAL.append("imageio + imageio-ffmpeg")

TOOL_INFO: List[Tuple[str, str, str, str]] = [
    ("select", "↖", "Выделение", "V"),
    ("transform", "⟳", "Трансформация, pivot", "Q"),
    ("brush", "✎", "Растровая кисть", "B"),
    ("pen", "✒", "Перо Безье", "P"),
    ("rect", "▭", "Прямоугольник", "R"),
    ("ellipse", "◯", "Эллипс", "E"),
    ("line", "╱", "Линия", "L"),
    ("polygon", "⬡", "Полигон", "G"),
    ("fill", "▧", "Заливка", "K"),
    ("eraser", "⌫", "Ластик", "X"),
    ("text", "T", "Текст", "T"),
]
TOOL_NAMES = {tid: name for tid, _, name, _ in TOOL_INFO}

DARK_QSS = """
* { color: #dce6f5; font-family: "Segoe UI", "Arial", sans-serif; }
QMainWindow, QWidget { background: #12151b; }
QToolTip { color: #eaf2ff; background: #202735; border: 1px solid #4cc2ff; padding: 4px; }
QMenuBar { background: #171b23; border-bottom: 1px solid #272e3b; }
QMenuBar::item { background: transparent; padding: 6px 10px; }
QMenuBar::item:selected { background: #263448; border-radius: 3px; }
QMenu { background: #1b202a; border: 1px solid #39445a; padding: 4px; }
QMenu::item { padding: 6px 24px; border-radius: 3px; }
QMenu::item:selected { background: #2d4b68; }
QMenu::separator { height: 1px; background: #323b4c; margin: 4px 8px; }
QToolBar { background: #171b23; border: 0px; spacing: 4px; padding: 4px; }
QToolBar::separator { background: #313a4b; width: 1px; margin: 4px 6px; }
QToolButton, QPushButton { background: #202634; border: 1px solid #364155; border-radius: 5px; padding: 5px 8px; }
QToolButton:hover, QPushButton:hover { background: #29374c; border-color: #4cc2ff; }
QToolButton:checked, QPushButton:checked { background: #1d516b; border-color: #4cc2ff; color: #ffffff; }
QToolButton:pressed, QPushButton:pressed { background: #173e56; }
QToolButton:disabled, QPushButton:disabled { color: #667086; background: #1a1f29; border-color: #2a3240; }
QGroupBox { border: 1px solid #30394a; border-radius: 6px; margin-top: 10px; padding-top: 8px; font-weight: 600; color: #a9bdd8; }
QGroupBox::title { subcontrol-origin: margin; left: 9px; padding: 0 5px; }
QLabel { color: #b8c7dc; }
QLineEdit, QComboBox, QListWidget, QTextEdit {
    background: #10141b; border: 1px solid #313b4d; border-radius: 4px;
    padding: 4px 6px; selection-background-color: #2f6f93;
}
QSpinBox, QDoubleSpinBox {
    background: #10141b; color: #dce6f5; padding: 3px 6px;
    selection-background-color: #2f6f93;
}
QLineEdit:focus, QComboBox:focus, QListWidget:focus {
    border-color: #4cc2ff;
}
QComboBox::drop-down { border: 0px; }
QComboBox QAbstractItemView { background: #151a23; border: 1px solid #3a465b; selection-background-color: #2d5f7d; }
QSlider::groove:horizontal { height: 5px; background: #2a3240; border-radius: 2px; }
QSlider::handle:horizontal { width: 13px; margin: -5px 0; background: #4cc2ff; border-radius: 6px; }
QSlider::sub-page:horizontal { background: #2d7ea6; border-radius: 2px; }
QTabWidget::pane { border: 1px solid #30394a; border-radius: 5px; top: -1px; }
QTabBar::tab { background: #1a1f29; border: 1px solid #30394a; padding: 7px 12px; border-top-left-radius: 5px; border-top-right-radius: 5px; }
QTabBar::tab:selected { background: #24384c; border-bottom-color: #24384c; color: #ffffff; }
QDockWidget { titlebar-close-icon: none; }
QDockWidget::title { background: #1a202b; border: 1px solid #2d3647; padding: 6px; text-align: left; }
QStatusBar { background: #171b23; border-top: 1px solid #2b3444; }
QStatusBar::item { border: 0px; }
QScrollArea { border: 0px; background: #10141b; }
QScrollBar:horizontal, QScrollBar:vertical { background: #141922; border: 0px; }
QScrollBar::handle:horizontal, QScrollBar::handle:vertical { background: #39465b; border-radius: 4px; min-width: 22px; min-height: 22px; }
QScrollBar::handle:horizontal:hover, QScrollBar::handle:vertical:hover { background: #4b607c; }
QScrollBar::add-line, QScrollBar::sub-line { background: transparent; border: 0px; }
QListWidget { outline: 0px; }
QListWidget::item:selected { background: #265575; border: 1px solid #4cc2ff; border-radius: 4px; }
QCheckBox::indicator { width: 15px; height: 15px; border: 1px solid #46536a; background: #10141b; border-radius: 3px; }
QCheckBox::indicator:checked { background: #4cc2ff; border-color: #4cc2ff; }
QProgressDialog { background: #171b23; }
"""


# ---------------------------------------------------------------------------
# Общие утилиты
# ---------------------------------------------------------------------------

def uid(prefix: str = "id") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def shortest_angle(a: float, b: float, t: float) -> float:
    d = ((b - a + 180.0) % 360.0) - 180.0
    return a + d * t


def qcolor(value: Any, alpha: float = 1.0) -> QColor:
    if isinstance(value, QColor):
        c = QColor(value)
    else:
        c = QColor(str(value if value is not None else "#ffffff"))
    if not c.isValid():
        c = QColor("#ffffff")
    c.setAlphaF(clamp(c.alphaF() * float(alpha), 0.0, 1.0))
    return c


def qcolor_to_hex(c: QColor, include_alpha: bool = False) -> str:
    if not c.isValid():
        return "#ffffffff" if include_alpha else "#ffffff"
    fmt = QColor.NameFormat.HexArgb if include_alpha else QColor.NameFormat.HexRgb
    return c.name(fmt).upper()


def lerp_color(a: Any, b: Any, t: float) -> str:
    ca, cb = qcolor(a, 1.0), qcolor(b, 1.0)
    ar, ag, ab, aa = ca.getRgbF()
    br, bg, bb, ba = cb.getRgbF()
    c = QColor.fromRgbF(
        lerp(ar, br, t), lerp(ag, bg, t), lerp(ab, bb, t), lerp(aa, ba, t)
    )
    return qcolor_to_hex(c, True)


def css_color(c: QColor) -> str:
    r, g, b, _ = c.getRgbF()
    return f"rgba({int(r * 255)}, {int(g * 255)}, {int(b * 255)}, {c.alphaF():.3f})"


def contrast_text(c: QColor) -> str:
    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
    return "#10151c" if lum > 145 else "#f4f8ff"


# ---------------------------------------------------------------------------
# Иконка приложения
# ---------------------------------------------------------------------------

def app_icon(size: int = 256) -> QIcon:
    """Программно нарисованная иконка приложения — без внешних файлов."""
    pix = QPixmap(size, size)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    rect = QRectF(size * 0.06, size * 0.06, size * 0.88, size * 0.88)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#1d516b"))
    grad.setColorAt(1.0, QColor("#123047"))
    p.setPen(QPen(QColor("#4cc2ff"), size * 0.032))
    p.setBrush(QBrush(grad))
    p.drawRoundedRect(rect, size * 0.18, size * 0.18)
    pen = QPen(QColor("#eaf6ff"), size * 0.072)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(QBrush(Qt.BrushStyle.NoBrush))
    p.drawLine(QPointF(size * 0.27, size * 0.74), QPointF(size * 0.50, size * 0.26))
    p.drawLine(QPointF(size * 0.50, size * 0.26), QPointF(size * 0.73, size * 0.74))
    pen.setColor(QColor("#ffbe5a"))
    pen.setWidthF(size * 0.06)
    p.setPen(pen)
    p.drawLine(QPointF(size * 0.365, size * 0.585), QPointF(size * 0.635, size * 0.585))
    p.end()
    return QIcon(pix)


def dark_palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor("#12151b"))
    pal.setColor(QPalette.ColorRole.WindowText, QColor("#dce6f5"))
    pal.setColor(QPalette.ColorRole.Base, QColor("#10141b"))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#171c25"))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#202735"))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#eaf2ff"))
    pal.setColor(QPalette.ColorRole.Text, QColor("#dce6f5"))
    pal.setColor(QPalette.ColorRole.Button, QColor("#202634"))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor("#dce6f5"))
    pal.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorRole.Link, QColor("#4cc2ff"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor("#2f6f93"))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#667086"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#667086"))
    return pal


def make_icon(glyph: str, accent: str = "#dce8fa", size: int = 32) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setBrush(QColor(31, 38, 51))
    p.setPen(QPen(QColor(61, 73, 94), 1))
    p.drawRoundedRect(QRectF(1, 1, size - 2, size - 2), 7, 7)
    f = QFont("Segoe UI Symbol", max(11, int(size * 0.48)))
    p.setFont(f)
    p.setPen(QColor(accent))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, glyph)
    p.end()
    return QIcon(pix)


def tween_factor(t: float, tween: str, ease: float) -> float:
    t = clamp(t, 0.0, 1.0)
    if tween == "classic":
        return t
    e = clamp(float(ease or 0.0), -1.0, 1.0)
    if e > 0.0:
        return clamp(t ** (1.0 + e * 2.5), 0.0, 1.0)
    if e < 0.0:
        return clamp(1.0 - (1.0 - t) ** (1.0 + abs(e) * 2.5), 0.0, 1.0)
    return smoothstep(t)


# ---------------------------------------------------------------------------
# Пути, геометрия, сериализация QPainterPath
# ---------------------------------------------------------------------------

def path_from_commands(commands: Iterable[Any]) -> QPainterPath:
    p = QPainterPath()
    started = False
    for raw in commands or []:
        if not isinstance(raw, (list, tuple)) or not raw:
            continue
        tag = str(raw[0]).upper()
        vals = [float(v) for v in raw[1:]]
        if tag == "M" and len(vals) >= 2:
            p.moveTo(QPointF(vals[0], vals[1]))
            started = True
        elif tag == "L" and len(vals) >= 2:
            if not started:
                p.moveTo(QPointF(0, 0))
                started = True
            p.lineTo(QPointF(vals[0], vals[1]))
        elif tag == "C" and len(vals) >= 6:
            if not started:
                p.moveTo(QPointF(0, 0))
                started = True
            p.cubicTo(
                QPointF(vals[0], vals[1]),
                QPointF(vals[2], vals[3]),
                QPointF(vals[4], vals[5]),
            )
        elif tag == "Q" and len(vals) >= 4:
            if not started:
                p.moveTo(QPointF(0, 0))
                started = True
            p.quadTo(QPointF(vals[0], vals[1]), QPointF(vals[2], vals[3]))
        elif tag == "Z":
            if started:
                p.closeSubpath()
    return p


def commands_from_path(path: QPainterPath) -> List[List[Any]]:
    out: List[List[Any]] = []
    n = path.elementCount()
    i = 0
    sub_start: Optional[QPointF] = None
    while i < n:
        e = path.elementAt(i)
        if e.isMoveTo():
            sub_start = QPointF(e.x, e.y)
            out.append(["M", float(e.x), float(e.y)])
            i += 1
        elif e.isLineTo():
            next_is_move = i + 1 < n and path.elementAt(i + 1).isMoveTo()
            pt = QPointF(e.x, e.y)
            if sub_start is not None and (i == n - 1 or next_is_move) and (pt - sub_start).manhattanLength() < 0.01:
                out.append(["Z"])
            else:
                out.append(["L", float(e.x), float(e.y)])
            i += 1
        elif e.isCurveTo():
            if i + 2 < n:
                c1 = e
                c2 = path.elementAt(i + 1)
                end = path.elementAt(i + 2)
                out.append([
                    "C",
                    float(c1.x), float(c1.y),
                    float(c2.x), float(c2.y),
                    float(end.x), float(end.y),
                ])
                i += 3
            else:
                i += 1
        else:
            i += 1
    return out


def shift_commands(commands: Iterable[Any], dx: float, dy: float) -> List[List[Any]]:
    out: List[List[Any]] = []
    for raw in commands or []:
        cmd = list(raw)
        if not cmd:
            continue
        tag = str(cmd[0]).upper()
        vals = cmd[1:]
        if tag in ("M", "L"):
            for j in range(0, len(vals) - 1, 2):
                vals[j] = float(vals[j]) - dx
                vals[j + 1] = float(vals[j + 1]) - dy
        elif tag == "C":
            for j in range(0, min(6, len(vals)), 2):
                vals[j] = float(vals[j]) - dx
                vals[j + 1] = float(vals[j + 1]) - dy
        elif tag == "Q":
            for j in range(0, min(4, len(vals)), 2):
                vals[j] = float(vals[j]) - dx
                vals[j + 1] = float(vals[j + 1]) - dy
        out.append([tag] + vals)
    return out


def interpolate_commands(a: Any, b: Any, t: float) -> Any:
    if not isinstance(a, list) or not isinstance(b, list) or len(a) != len(b):
        return copy.deepcopy(a)
    out: List[Any] = []
    for ca, cb in zip(a, b):
        if not isinstance(ca, list) or not isinstance(cb, list) or len(ca) != len(cb) or ca[0] != cb[0]:
            return copy.deepcopy(a)
        cmd = [ca[0]]
        for va, vb in zip(ca[1:], cb[1:]):
            if isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                cmd.append(lerp(float(va), float(vb), t))
            else:
                cmd.append(va)
        out.append(cmd)
    return out


def full_transform(data: Dict[str, Any]) -> QTransform:
    """T(x,y) * T(pivot) * R * S * T(-pivot)."""
    t = QTransform()
    t.translate(float(data.get("x", 0.0)), float(data.get("y", 0.0)))
    t.translate(float(data.get("pivot_x", 0.0)), float(data.get("pivot_y", 0.0)))
    t.rotate(float(data.get("rotation", 0.0)))
    t.scale(float(data.get("scale_x", 1.0) or 1.0), float(data.get("scale_y", 1.0) or 1.0))
    t.translate(-float(data.get("pivot_x", 0.0)), -float(data.get("pivot_y", 0.0)))
    return t


def origin_world(data: Dict[str, Any]) -> QPointF:
    return full_transform(data).map(QPointF(0, 0))


def set_pivot_keep_visual(data: Dict[str, Any], new_px: float, new_py: float) -> None:
    before = origin_world(data)
    candidate = copy.deepcopy(data)
    candidate["pivot_x"] = float(new_px)
    candidate["pivot_y"] = float(new_py)
    after = origin_world(candidate)
    candidate["x"] = float(candidate.get("x", 0.0)) + before.x() - after.x()
    candidate["y"] = float(candidate.get("y", 0.0)) + before.y() - after.y()
    data.clear()
    data.update(candidate)


def object_font(data: Dict[str, Any]) -> QFont:
    f = QFont(str(data.get("font_family", "Segoe UI")))
    f.setPointSizeF(max(1.0, float(data.get("font_size", 48))))
    f.setBold(bool(data.get("bold", False)))
    f.setItalic(bool(data.get("italic", False)))
    return f


def local_bounds(data: Dict[str, Any]) -> QRectF:
    typ = data.get("type", "path")
    margin = max(2.0, float(data.get("stroke_width", 2.0)) / 2.0 + 1.0)
    if typ == "path":
        p = path_from_commands(data.get("path", []))
        r = p.boundingRect() if not p.isEmpty() else QRectF(0, 0, 1, 1)
        return r.adjusted(-margin, -margin, margin, margin)
    if typ == "shape":
        if data.get("shape") == "line":
            pts = data.get("points", [[0, 0], [10, 10]])
            poly = QPolygonF([QPointF(float(x), float(y)) for x, y in pts])
            r = poly.boundingRect()
        else:
            r = QRectF(*[float(v) for v in data.get("rect", [0, 0, 10, 10])])
            if data.get("shape") == "polygon":
                pts = data.get("points", [])
                if pts:
                    r = QPolygonF([QPointF(float(x), float(y)) for x, y in pts]).boundingRect()
        if r.width() <= 0:
            r.setWidth(1)
        if r.height() <= 0:
            r.setHeight(1)
        return r.adjusted(-margin, -margin, margin, margin)
    if typ == "text":
        fm = QFontMetricsF(object_font(data))
        text = str(data.get("text", ""))
        w = max(1.0, fm.horizontalAdvance(text))
        h = max(1.0, fm.height())
        return QRectF(0, 0, w, h).adjusted(-margin, -margin, margin, margin)
    if typ == "raster":
        w = max(1.0, float(data.get("w", data.get("rect", [0, 0, 1, 1])[2])))
        h = max(1.0, float(data.get("h", data.get("rect", [0, 0, 1, 1])[3])))
        return QRectF(0, 0, w, h).adjusted(-margin, -margin, margin, margin)
    r = QRectF(*[float(v) for v in data.get("rect", [0, 0, 100, 100])])
    if r.width() <= 0:
        r.setWidth(1)
    if r.height() <= 0:
        r.setHeight(1)
    return r.adjusted(-margin, -margin, margin, margin)


def local_shape_path(data: Dict[str, Any]) -> QPainterPath:
    typ = data.get("type", "path")
    width = max(0.75, float(data.get("stroke_width", 2.0)))
    stroker = QPainterPathStroker()
    stroker.setWidth(width)
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    base = QPainterPath()
    if typ == "path":
        base = path_from_commands(data.get("path", []))
    elif typ == "shape":
        shape = data.get("shape", "rect")
        if shape == "line":
            pts = data.get("points", [[0, 0], [10, 10]])
            base.moveTo(QPointF(float(pts[0][0]), float(pts[0][1])))
            base.lineTo(QPointF(float(pts[1][0]), float(pts[1][1])))
            return stroker.createStroke(base)
        elif shape == "ellipse":
            base.addEllipse(QRectF(*[float(v) for v in data.get("rect", [0, 0, 10, 10])]))
        elif shape == "polygon":
            pts = data.get("points", [])
            if pts:
                poly = QPolygonF([QPointF(float(x), float(y)) for x, y in pts])
                base.addPolygon(poly)
                base.closeSubpath()
        else:
            base.addRect(QRectF(*[float(v) for v in data.get("rect", [0, 0, 10, 10])]))
    elif typ == "text":
        fm = QFontMetricsF(object_font(data))
        base.addText(QPointF(0, fm.ascent()), object_font(data), str(data.get("text", "")))
        return base
    elif typ == "raster":
        w = max(1.0, float(data.get("w", data.get("rect", [0, 0, 1, 1])[2])))
        h = max(1.0, float(data.get("h", data.get("rect", [0, 0, 1, 1])[3])))
        base.addRect(QRectF(0, 0, w, h))
        return base
    else:
        base.addRect(QRectF(*[float(v) for v in data.get("rect", [0, 0, 100, 100])]))
        return base

    result = QPainterPath()
    if qcolor(data.get("fill", "#00000000"), 1.0).alpha() > 0:
        result = base
    outline = stroker.createStroke(base)
    return result.united(outline) if not result.isEmpty() else outline


def object_bounds(data: Dict[str, Any]) -> QRectF:
    return full_transform(data).mapRect(local_bounds(data))


def objects_union_bounds(objects: Iterable[Dict[str, Any]]) -> QRectF:
    r = QRectF()
    for obj in objects:
        br = object_bounds(obj)
        r = br if r.isNull() else r.united(br)
    if r.isNull():
        return QRectF(0, 0, 1, 1)
    return r


def finalize_object(obj: Dict[str, Any]) -> Dict[str, Any]:
    r = local_bounds(obj)
    obj["pivot_x"] = r.center().x()
    obj["pivot_y"] = r.center().y()
    return obj


def apply_changes_to_data(data: Dict[str, Any], changes: Dict[str, Any]) -> None:
    if "pivot_x" in changes or "pivot_y" in changes:
        set_pivot_keep_visual(
            data,
            float(changes.get("pivot_x", data.get("pivot_x", 0.0))),
            float(changes.get("pivot_y", data.get("pivot_y", 0.0))),
        )
    for key, value in changes.items():
        if key.startswith("pivot_"):
            continue
        data[key] = value


def handle_point(rect: QRectF, name: str) -> QPointF:
    l, t, r, b = rect.left(), rect.top(), rect.right(), rect.bottom()
    cx, cy = rect.center().x(), rect.center().y()
    return {
        "nw": QPointF(l, t), "n": QPointF(cx, t), "ne": QPointF(r, t),
        "e": QPointF(r, cy), "se": QPointF(r, b), "s": QPointF(cx, b),
        "sw": QPointF(l, b), "w": QPointF(l, cy),
    }.get(name, rect.center())


def opposite_handle(name: str) -> str:
    return {
        "nw": "se", "n": "s", "ne": "sw", "e": "w", "se": "nw",
        "s": "n", "sw": "ne", "w": "e",
    }.get(name, "se")


def pen_path_from_nodes(nodes: List[Dict[str, Any]], closed: bool = False) -> QPainterPath:
    if not nodes:
        return QPainterPath()
    p = QPainterPath(QPointF(*nodes[0]["p"]))
    for i in range(1, len(nodes)):
        prev, cur = nodes[i - 1], nodes[i]
        p.cubicTo(
            QPointF(*prev["out"]),
            QPointF(*cur["in"]),
            QPointF(*cur["p"]),
        )
    if closed and len(nodes) >= 3:
        last, first = nodes[-1], nodes[0]
        p.cubicTo(QPointF(*last["out"]), QPointF(*first["in"]), QPointF(*first["p"]))
        p.closeSubpath()
    return p


# ---------------------------------------------------------------------------
# Изображения
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=192)
def qimage_from_base64(text: str) -> QImage:
    try:
        raw = base64.b64decode(text or "")
        img = QImage()
        if img.loadFromData(raw, "PNG"):
            return img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    except Exception:
        pass
    return QImage()


def qimage_to_base64(img: QImage) -> str:
    if img.isNull():
        img = QImage(1, 1, QImage.Format.Format_ARGB32)
        img.fill(QColor(0, 0, 0, 0))
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.convertToFormat(QImage.Format.Format_ARGB32).save(buf, "PNG")
    data = bytes(buf.data())
    buf.close()
    return base64.b64encode(data).decode("ascii")


def qimage_to_pil(img: QImage) -> Image.Image:
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.convertToFormat(QImage.Format.Format_ARGB32).save(buf, "PNG")
    data = bytes(buf.data())
    buf.close()
    return Image.open(io.BytesIO(data)).convert("RGBA")


def flatten_rgba(img: Image.Image, bg_rgb: Tuple[int, int, int], size: Optional[Tuple[int, int]] = None) -> Image.Image:
    img = img.convert("RGBA")
    if size is not None and img.size != size:
        canvas = Image.new("RGBA", size, bg_rgb + (255,))
        canvas.alpha_composite(img, (0, 0))
        img = canvas
    base = Image.new("RGB", img.size, bg_rgb)
    base.paste(img, mask=img.getchannel("A"))
    return base


# ---------------------------------------------------------------------------
# Модель проекта
# ---------------------------------------------------------------------------

def new_frame(kind: str = "blank", objects: Optional[List[Dict[str, Any]]] = None,
              tween: str = "none", ease: float = 0.0, label: str = "") -> Dict[str, Any]:
    return {
        "kind": "blank" if kind == "blank" else "key",
        "objects": copy.deepcopy(objects or []),
        "tween": tween if tween in ("none", "motion", "classic") else "none",
        "ease": clamp(float(ease), -1.0, 1.0),
        "label": str(label or ""),
    }


def new_layer(name: str) -> Dict[str, Any]:
    return {
        "id": uid("layer"),
        "name": name,
        "visible": True,
        "locked": False,
        "opacity": 1.0,
        "frames": {"0": new_frame("blank")},
    }


def make_object(type_name: str, x: float = 0.0, y: float = 0.0,
                name: str = "", style: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    style = style or {}
    return {
        "id": uid("obj"),
        "type": type_name,
        "name": name or type_name,
        "x": float(x), "y": float(y),
        "rotation": 0.0, "scale_x": 1.0, "scale_y": 1.0,
        "pivot_x": 0.0, "pivot_y": 0.0,
        "opacity": float(style.get("opacity", 1.0)),
        "fill": style.get("fill", "#4CC2FF"),
        "stroke": style.get("stroke", "#F2F7FF"),
        "stroke_width": float(style.get("stroke_width", 4.0)),
        "visible": True,
        "locked": False,
    }


def create_default_project() -> Dict[str, Any]:
    layer = new_layer("Слой 1")
    return {
        "format": PROJECT_FORMAT,
        "name": "Безымянный проект",
        "width": 1280,
        "height": 720,
        "fps": 24.0,
        "frame_count": 120,
        "background": "#FFFFFF",
        "layers": [layer],
        "symbols": [],
        "onion": {"enabled": False, "prev": 1, "next": 1, "opacity": 0.30},
        "grid": {"enabled": False, "size": 32},
        "tool_style": {
            "fill": "#4CC2FF",
            "stroke": "#EAF3FF",
            "stroke_width": 4.0,
            "opacity": 1.0,
            "font_family": "Segoe UI",
            "font_size": 48.0,
        },
        "playhead": 0,
        "ui": {"active_layer_id": layer["id"], "zoom": 100, "frame_width": DEFAULT_FW},
    }


def normalize_object(obj: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(obj, dict):
        return None
    o = copy.deepcopy(obj)
    o["id"] = str(o.get("id") or uid("obj"))
    o["type"] = str(o.get("type") or "path")
    o["name"] = str(o.get("name") or o["type"])
    for key, default in (
        ("x", 0.0), ("y", 0.0), ("rotation", 0.0),
        ("scale_x", 1.0), ("scale_y", 1.0),
        ("pivot_x", 0.0), ("pivot_y", 0.0),
        ("opacity", 1.0), ("stroke_width", 2.0),
    ):
        try:
            o[key] = float(o.get(key, default))
        except (TypeError, ValueError):
            o[key] = float(default)
    o["opacity"] = clamp(o["opacity"], 0.0, 1.0)
    o["scale_x"] = o["scale_x"] or 1.0
    o["scale_y"] = o["scale_y"] or 1.0
    o["fill"] = str(o.get("fill") or "#00000000")
    o["stroke"] = str(o.get("stroke") or "#FFFFFF")
    o["visible"] = bool(o.get("visible", True))
    o["locked"] = bool(o.get("locked", False))
    if o["type"] == "path":
        cmds = []
        for c in o.get("path", []) or []:
            if isinstance(c, (list, tuple)) and c:
                cmds.append(list(c))
        o["path"] = cmds
        o["closed"] = bool(o.get("closed", False))
    elif o["type"] == "shape":
        o["shape"] = str(o.get("shape") or "rect")
        rect = o.get("rect") or [0, 0, 10, 10]
        o["rect"] = [float(v) for v in rect] if isinstance(rect, (list, tuple)) and len(rect) >= 4 else [0.0, 0.0, 10.0, 10.0]
        pts = []
        for p in o.get("points", []) or []:
            if isinstance(p, (list, tuple)) and len(p) >= 2:
                pts.append([float(p[0]), float(p[1])])
        o["points"] = pts
        o["closed"] = bool(o.get("closed", o["shape"] == "polygon"))
    elif o["type"] == "raster":
        o["image"] = str(o.get("image") or "")
        rect = o.get("rect") or [0, 0, 1, 1]
        o["rect"] = [float(v) for v in rect] if isinstance(rect, (list, tuple)) and len(rect) >= 4 else [0.0, 0.0, 1.0, 1.0]
        try:
            o["w"] = float(o.get("w", o["rect"][2]))
            o["h"] = float(o.get("h", o["rect"][3]))
        except (TypeError, ValueError):
            o["w"], o["h"] = 1.0, 1.0
    elif o["type"] == "text":
        o["text"] = str(o.get("text") or "")
        o["font_family"] = str(o.get("font_family") or "Segoe UI")
        try:
            o["font_size"] = float(o.get("font_size", 48.0))
        except (TypeError, ValueError):
            o["font_size"] = 48.0
        o["bold"] = bool(o.get("bold", False))
        o["italic"] = bool(o.get("italic", False))
    elif o["type"] == "symbol":
        o["symbol_id"] = str(o.get("symbol_id") or "")
        rect = o.get("rect") or [0, 0, 100, 100]
        o["rect"] = [float(v) for v in rect] if isinstance(rect, (list, tuple)) and len(rect) >= 4 else [0.0, 0.0, 100.0, 100.0]
    return o


def normalize_frame(frame: Any) -> Dict[str, Any]:
    if not isinstance(frame, dict):
        return new_frame("blank")
    objects = []
    for obj in frame.get("objects", []) or []:
        no = normalize_object(obj)
        if no is not None:
            objects.append(no)
    kind = "blank" if frame.get("kind") == "blank" else "key"
    tween = str(frame.get("tween") or "none")
    if tween not in ("none", "motion", "classic"):
        tween = "none"
    try:
        ease = clamp(float(frame.get("ease", 0.0)), -1.0, 1.0)
    except (TypeError, ValueError):
        ease = 0.0
    return {
        "kind": kind,
        "objects": objects,
        "tween": tween,
        "ease": ease,
        "label": str(frame.get("label") or ""),
    }


def normalize_symbol(sym: Any) -> Dict[str, Any]:
    if not isinstance(sym, dict):
        sym = {}
    objects = []
    for obj in sym.get("objects", []) or []:
        no = normalize_object(obj)
        if no is not None:
            objects.append(no)
    r = objects_union_bounds(objects)
    if abs(r.left()) > 0.01 or abs(r.top()) > 0.01:
        for o in objects:
            o["x"] -= r.left()
            o["y"] -= r.top()
        r.translate(-r.left(), -r.top())
    try:
        w = max(1.0, float(sym.get("width", r.width())))
        h = max(1.0, float(sym.get("height", r.height())))
    except (TypeError, ValueError):
        w, h = max(1.0, r.width()), max(1.0, r.height())
    return {
        "id": str(sym.get("id") or uid("sym")),
        "name": str(sym.get("name") or "Символ"),
        "width": w,
        "height": h,
        "objects": objects,
    }


def normalize_project(data: Any) -> Dict[str, Any]:
    base = create_default_project()
    if not isinstance(data, dict):
        return base
    p = copy.deepcopy(data)
    out = create_default_project()
    out["format"] = PROJECT_FORMAT
    out["name"] = str(p.get("name") or out["name"])
    try:
        out["width"] = int(clamp(int(p.get("width", out["width"])), 16, 8192))
        out["height"] = int(clamp(int(p.get("height", out["height"])), 16, 8192))
    except (TypeError, ValueError):
        pass
    try:
        out["fps"] = float(clamp(float(p.get("fps", out["fps"])), 1.0, 120.0))
        out["frame_count"] = int(clamp(int(p.get("frame_count", out["frame_count"])), 1, 6000))
    except (TypeError, ValueError):
        pass
    bg = str(p.get("background") or "#FFFFFF")
    out["background"] = bg if QColor(bg).isValid() else "#FFFFFF"

    layers = []
    for raw in p.get("layers", []) or []:
        if not isinstance(raw, dict):
            continue
        frames: Dict[str, Any] = {}
        raw_frames = raw.get("frames", {}) or {}
        for key, value in raw_frames.items():
            try:
                idx = int(key)
            except (TypeError, ValueError):
                continue
            if idx < 0:
                continue
            frames[str(idx)] = normalize_frame(value)
            out["frame_count"] = max(out["frame_count"], idx + 1)
        if not frames:
            frames["0"] = new_frame("blank")
        try:
            opacity = clamp(float(raw.get("opacity", 1.0)), 0.0, 1.0)
        except (TypeError, ValueError):
            opacity = 1.0
        layers.append({
            "id": str(raw.get("id") or uid("layer")),
            "name": str(raw.get("name") or f"Слой {len(layers) + 1}"),
            "visible": bool(raw.get("visible", True)),
            "locked": bool(raw.get("locked", False)),
            "opacity": opacity,
            "frames": frames,
        })
    if not layers:
        layers = out["layers"]
    out["layers"] = layers

    symbols = [normalize_symbol(s) for s in p.get("symbols", []) or []]
    sym_map = {s["id"]: s for s in symbols}
    for layer in out["layers"]:
        for frame in layer["frames"].values():
            for obj in frame["objects"]:
                if obj["type"] == "symbol":
                    sym = sym_map.get(obj.get("symbol_id"))
                    if sym:
                        obj["rect"] = [0.0, 0.0, float(sym["width"]), float(sym["height"])]
                        obj["name"] = sym["name"]
    out["symbols"] = symbols

    onion = p.get("onion", {}) or {}
    out["onion"] = {
        "enabled": bool(onion.get("enabled", out["onion"]["enabled"])),
        "prev": int(clamp(int(onion.get("prev", out["onion"]["prev"])), 0, 5)),
        "next": int(clamp(int(onion.get("next", out["onion"]["next"])), 0, 5)),
        "opacity": clamp(float(onion.get("opacity", out["onion"]["opacity"])), 0.02, 0.9),
    }
    grid = p.get("grid", {}) or {}
    out["grid"] = {
        "enabled": bool(grid.get("enabled", out["grid"]["enabled"])),
        "size": int(clamp(int(grid.get("size", out["grid"]["size"])), 4, 512)),
    }
    ts = p.get("tool_style", {}) or {}
    out["tool_style"].update({
        "fill": str(ts.get("fill") or out["tool_style"]["fill"]),
        "stroke": str(ts.get("stroke") or out["tool_style"]["stroke"]),
        "stroke_width": clamp(float(ts.get("stroke_width", out["tool_style"]["stroke_width"])), 0.0, 200.0),
        "opacity": clamp(float(ts.get("opacity", out["tool_style"]["opacity"])), 0.0, 1.0),
        "font_family": str(ts.get("font_family") or out["tool_style"]["font_family"]),
        "font_size": clamp(float(ts.get("font_size", out["tool_style"]["font_size"])), 4.0, 400.0),
    })
    out["playhead"] = int(clamp(int(p.get("playhead", 0)), 0, out["frame_count"] - 1))
    ui = p.get("ui", {}) or {}
    active = str(ui.get("active_layer_id") or out["layers"][0]["id"])
    if active not in {l["id"] for l in out["layers"]}:
        active = out["layers"][0]["id"]
    out["ui"] = {
        "active_layer_id": active,
        "zoom": int(clamp(int(ui.get("zoom", 100)), 10, 800)),
        "frame_width": int(clamp(int(ui.get("frame_width", DEFAULT_FW)), 8, 48)),
    }
    return out


def layer_keys(layer: Dict[str, Any]) -> List[int]:
    keys = []
    for k in layer.get("frames", {}).keys():
        try:
            keys.append(int(k))
        except (TypeError, ValueError):
            continue
    return sorted(keys)


def previous_keyframe(layer: Dict[str, Any], frame: int) -> Tuple[Optional[int], Optional[Dict[str, Any]]]:
    candidates = [k for k in layer_keys(layer) if k <= frame]
    if not candidates:
        return None, None
    idx = candidates[-1]
    return idx, layer["frames"].get(str(idx))


def next_keyframe_index(layer: Dict[str, Any], frame: int) -> Optional[int]:
    for k in layer_keys(layer):
        if k > frame:
            return k
    return None


def interpolate_object(a: Dict[str, Any], b: Dict[str, Any], t: float) -> Dict[str, Any]:
    o = copy.deepcopy(a)
    if a.get("type") != b.get("type"):
        return o
    numeric = (
        "x", "y", "scale_x", "scale_y", "opacity", "stroke_width",
        "pivot_x", "pivot_y", "font_size",
    )
    for key in numeric:
        if key in a and key in b:
            try:
                o[key] = lerp(float(a[key]), float(b[key]), t)
            except (TypeError, ValueError):
                pass
    if "rotation" in a and "rotation" in b:
        try:
            o["rotation"] = shortest_angle(float(a["rotation"]), float(b["rotation"]), t)
        except (TypeError, ValueError):
            pass
    for key in ("fill", "stroke"):
        if key in a and key in b:
            o[key] = lerp_color(a[key], b[key], t)
    if a.get("type") == "path":
        o["path"] = interpolate_commands(a.get("path", []), b.get("path", []), t)
    elif a.get("type") == "shape":
        for key in ("rect", "points"):
            av, bv = a.get(key), b.get(key)
            if isinstance(av, list) and isinstance(bv, list):
                if key == "rect" and len(av) == len(bv) == 4:
                    o[key] = [lerp(float(av[i]), float(bv[i]), t) for i in range(4)]
                elif key == "points" and len(av) == len(bv):
                    o[key] = [
                        [lerp(float(pa[0]), float(pb[0]), t), lerp(float(pa[1]), float(pb[1]), t)]
                        for pa, pb in zip(av, bv)
                    ]
    return o


def interpolate_object_lists(a_objects: List[Dict[str, Any]], b_objects: List[Dict[str, Any]],
                            t: float, tween: str) -> List[Dict[str, Any]]:
    bmap = {o["id"]: o for o in b_objects}
    amap = {o["id"]: o for o in a_objects}
    result: List[Dict[str, Any]] = []
    for a in a_objects:
        b = bmap.get(a["id"])
        if b is not None:
            result.append(interpolate_object(a, b, t))
        else:
            o = copy.deepcopy(a)
            if tween in ("motion", "classic"):
                o["opacity"] = clamp(float(o.get("opacity", 1.0)) * (1.0 - t), 0.0, 1.0)
            result.append(o)
    if t > 0.001:
        for b in b_objects:
            if b["id"] not in amap:
                o = copy.deepcopy(b)
                if tween in ("motion", "classic"):
                    o["opacity"] = clamp(float(o.get("opacity", 1.0)) * t, 0.0, 1.0)
                result.append(o)
    return result


def effective_objects(layer: Dict[str, Any], frame: int, frame_count: int) -> List[Dict[str, Any]]:
    frame = int(clamp(frame, 0, max(0, frame_count - 1)))
    start_idx, start_frame = previous_keyframe(layer, frame)
    if start_idx is None or start_frame is None:
        return []
    if frame == start_idx:
        return copy.deepcopy(start_frame.get("objects", []))
    next_idx = next_keyframe_index(layer, start_idx)
    if next_idx is None:
        return copy.deepcopy(start_frame.get("objects", []))
    end_idx = min(int(next_idx), max(int(frame_count), int(next_idx)))
    if end_idx <= start_idx:
        return copy.deepcopy(start_frame.get("objects", []))
    t = (frame - start_idx) / float(end_idx - start_idx)
    tween = start_frame.get("tween", "none")
    if tween not in ("motion", "classic"):
        return copy.deepcopy(start_frame.get("objects", []))
    f = tween_factor(t, tween, start_frame.get("ease", 0.0))
    end_frame = layer["frames"].get(str(next_idx))
    b_objects = end_frame.get("objects", []) if end_frame else []
    return interpolate_object_lists(start_frame.get("objects", []), b_objects, f, tween)


def reassign_object_ids(objects_by_frames: Iterable[Dict[str, Any]]) -> None:
    mapping: Dict[str, str] = {}
    for frame in objects_by_frames:
        for obj in frame.get("objects", []):
            old = obj.get("id", "")
            if old not in mapping:
                mapping[old] = uid("obj")
            obj["id"] = mapping[old]


# ---------------------------------------------------------------------------
# Создание объектов инструментами
# ---------------------------------------------------------------------------

def raster_stroke_object(points: List[QPointF], color: str, width: float,
                         opacity: float, name: str = "Растровый мазок") -> Dict[str, Any]:
    pts = [QPointF(p) for p in points] or [QPointF(0, 0)]
    min_x = min(p.x() for p in pts)
    min_y = min(p.y() for p in pts)
    max_x = max(p.x() for p in pts)
    max_y = max(p.y() for p in pts)
    pad = max(4.0, width * 2.0 + 4.0)
    w = int(math.ceil(max_x - min_x + pad * 2.0))
    h = int(math.ceil(max_y - min_y + pad * 2.0))
    img = QImage(max(1, w), max(1, h), QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(qcolor(color, opacity), max(0.5, width))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
    local = [QPointF(p.x() - min_x + pad, p.y() - min_y + pad) for p in pts]
    if len(local) == 1:
        painter.drawEllipse(local[0], max(0.5, width / 2.0), max(0.5, width / 2.0))
    else:
        for i in range(1, len(local)):
            painter.drawLine(local[i - 1], local[i])
    painter.end()
    obj = make_object("raster", min_x - pad, min_y - pad, name, {"opacity": 1.0})
    obj["image"] = qimage_to_base64(img)
    obj["w"], obj["h"] = float(w), float(h)
    obj["rect"] = [0.0, 0.0, float(w), float(h)]
    return finalize_object(obj)


def shape_object_from_points(tool: str, points: List[QPointF], style: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if len(points) < 2:
        return None
    start, end = QPointF(points[0]), QPointF(points[1])
    r = QRectF(start, end).normalized()
    if r.width() < 1:
        r.setWidth(1)
    if r.height() < 1:
        r.setHeight(1)
    obj = make_object("shape", r.left(), r.top(), {
        "rect": "Прямоугольник", "ellipse": "Эллипс", "line": "Линия"
    }.get(tool, "Фигура"), style)
    obj["rect"] = [0.0, 0.0, r.width(), r.height()]
    obj["shape"] = tool
    obj["fill"] = "#00000000" if tool == "line" else style.get("fill", "#4CC2FF")
    obj["stroke"] = style.get("stroke", "#EAF3FF")
    obj["stroke_width"] = float(style.get("stroke_width", 4.0))
    obj["opacity"] = float(style.get("opacity", 1.0))
    obj["points"] = [
        [start.x() - r.left(), start.y() - r.top()],
        [end.x() - r.left(), end.y() - r.top()],
    ]
    obj["closed"] = tool != "line"
    return finalize_object(obj)


def polygon_object_from_points(points: List[QPointF], style: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if len(points) < 3:
        return None
    xs = [p.x() for p in points]
    ys = [p.y() for p in points]
    x0, y0 = min(xs), min(ys)
    w, h = max(1.0, max(xs) - x0), max(1.0, max(ys) - y0)
    obj = make_object("shape", x0, y0, "Полигон", style)
    obj["shape"] = "polygon"
    obj["rect"] = [0.0, 0.0, w, h]
    obj["points"] = [[p.x() - x0, p.y() - y0] for p in points]
    obj["closed"] = True
    return finalize_object(obj)


def pen_object_from_nodes(nodes: List[Dict[str, Any]], closed: bool, style: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if len(nodes) < 2:
        return None
    path = pen_path_from_nodes(nodes, closed)
    width = float(style.get("stroke_width", 4.0))
    r = path.controlPointRect().adjusted(-width - 4, -width - 4, width + 4, width + 4)
    cmds = shift_commands(commands_from_path(path), r.left(), r.top())
    obj = make_object("path", r.left(), r.top(), "Кривая Безье", style)
    obj["path"] = cmds
    obj["closed"] = bool(closed)
    obj["fill"] = "#00000000"
    obj["stroke"] = style.get("stroke", "#EAF3FF")
    obj["stroke_width"] = width
    obj["opacity"] = float(style.get("opacity", 1.0))
    return finalize_object(obj)


def text_object_from_string(text: str, pos: QPointF, style: Dict[str, Any]) -> Dict[str, Any]:
    obj = make_object("text", pos.x(), pos.y(), "Текст", style)
    obj["text"] = text
    obj["font_family"] = style.get("font_family", "Segoe UI")
    obj["font_size"] = float(style.get("font_size", 48.0))
    obj["fill"] = style.get("fill", "#4CC2FF")
    obj["stroke"] = "#00000000"
    obj["stroke_width"] = 0.0
    obj["opacity"] = float(style.get("opacity", 1.0))
    return finalize_object(obj)


def symbol_instance_object(symbol: Dict[str, Any], pos: QPointF, style: Dict[str, Any]) -> Dict[str, Any]:
    w, h = max(1.0, float(symbol["width"])), max(1.0, float(symbol["height"]))
    obj = make_object("symbol", pos.x() - w / 2.0, pos.y() - h / 2.0, symbol["name"], style)
    obj["symbol_id"] = symbol["id"]
    obj["rect"] = [0.0, 0.0, w, h]
    return finalize_object(obj)


def eraser_area_path(points: List[QPointF], width: float) -> QPainterPath:
    stroke = QPainterPath()
    pts = [QPointF(p) for p in points] or [QPointF(0, 0)]
    stroke.moveTo(pts[0])
    for p in pts[1:]:
        stroke.lineTo(p)
    stroker = QPainterPathStroker()
    stroker.setWidth(max(1.0, width))
    stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
    stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return stroker.createStroke(stroke)


def apply_eraser_to_objects(objects: List[Dict[str, Any]], points: List[QPointF],
                           width: float, symbols: Dict[str, Dict[str, Any]]) -> bool:
    """Ластик реально вычитает область из растровых и векторных объектов."""
    if not objects or len(points) < 1:
        return False
    area = eraser_area_path(points, width)
    area_rect = area.boundingRect()
    changed = False
    for idx in range(len(objects) - 1, -1, -1):
        obj = objects[idx]
        typ = obj.get("type")
        if typ == "symbol":
            if object_bounds(obj).intersects(area_rect):
                del objects[idx]
                changed = True
            continue
        if typ == "raster":
            img = qimage_from_base64(str(obj.get("image", ""))).copy()
            if img.isNull():
                continue
            tr = full_transform(obj)
            inv, ok = tr.inverted()
            if not ok:
                continue
            local_area = inv.map(area)
            painter = QPainter(img)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(QColor(255, 255, 255, 255)))
            painter.drawPath(local_area)
            painter.end()
            obj["image"] = qimage_to_base64(img)
            obj["w"], obj["h"] = float(img.width()), float(img.height())
            obj["rect"] = [0.0, 0.0, float(img.width()), float(img.height())]
            changed = True
            continue

        tr = full_transform(obj)
        inv, ok = tr.inverted()
        if not ok:
            continue
        world_path = tr.map(local_shape_path(obj))
        if not world_path.boundingRect().intersects(area_rect):
            continue
        result = world_path.subtracted(area)
        local_result = inv.map(result)
        cmds = commands_from_path(local_result)
        if result.isEmpty() or len(cmds) < 2:
            del objects[idx]
            changed = True
            continue
        fill_hex = obj.get("fill", "#00000000")
        stroke_hex = obj.get("stroke", "#FFFFFF")
        if qcolor(fill_hex, 1.0).alpha() == 0:
            fill_hex = stroke_hex
        for key in ("image", "w", "h", "shape", "points", "text", "font_family", "font_size", "bold", "italic", "symbol_id"):
            obj.pop(key, None)
        obj["type"] = "path"
        obj["path"] = cmds
        obj["fill"] = fill_hex
        obj["stroke"] = "#00000000"
        obj["stroke_width"] = 0.0
        obj["closed"] = False
        obj["name"] = "Вырезанный контур"
        br = local_bounds(obj)
        set_pivot_keep_visual(obj, br.center().x(), br.center().y())
        changed = True
    return changed


# ---------------------------------------------------------------------------
# Отрисовка объектов
# ---------------------------------------------------------------------------

def draw_object_data(painter: QPainter, data: Dict[str, Any], symbols: Dict[str, Dict[str, Any]],
                     opacity_scale: float = 1.0, onion: Optional[Dict[str, Any]] = None,
                     depth: int = 0) -> None:
    if depth > 8 or not data.get("visible", True):
        return
    old_opacity = painter.opacity()
    painter.save()
    try:
        if onion is None:
            painter.setOpacity(clamp(old_opacity * opacity_scale * float(data.get("opacity", 1.0)), 0.0, 1.0))
        else:
            painter.setOpacity(clamp(old_opacity * opacity_scale, 0.0, 1.0))
        painter.setTransform(full_transform(data), True)

        typ = data.get("type", "path")
        if onion is None:
            fill = qcolor(data.get("fill", "#00000000"), 1.0)
            stroke = qcolor(data.get("stroke", "#FFFFFF"), 1.0)
            width = float(data.get("stroke_width", 2.0))
            pen = QPen(stroke, width) if stroke.alpha() > 0 and width > 0 else QPen(Qt.PenStyle.NoPen)
            if pen.style() != Qt.PenStyle.NoPen:
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            brush = QBrush(fill) if fill.alpha() > 0 else QBrush(Qt.BrushStyle.NoBrush)
        else:
            pen = QPen(QColor(onion["color"]), float(onion.get("width", 1.5)))
            pen.setStyle(Qt.PenStyle.DashLine)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCosmetic(True)
            brush = QBrush(Qt.BrushStyle.NoBrush)

        painter.setPen(pen)
        painter.setBrush(brush)

        if typ == "path":
            painter.drawPath(path_from_commands(data.get("path", [])))
        elif typ == "shape":
            shape = data.get("shape", "rect")
            rect = QRectF(*[float(v) for v in data.get("rect", [0, 0, 10, 10])])
            if shape == "line":
                pts = data.get("points", [[0, 0], [rect.width(), rect.height()]])
                if len(pts) >= 2:
                    painter.drawLine(QPointF(float(pts[0][0]), float(pts[0][1])),
                                     QPointF(float(pts[1][0]), float(pts[1][1])))
            elif shape == "ellipse":
                painter.drawEllipse(rect)
            elif shape == "polygon":
                pts = data.get("points", [])
                if pts:
                    painter.drawPolygon(QPolygonF([QPointF(float(x), float(y)) for x, y in pts]))
            else:
                painter.drawRect(rect)
        elif typ == "raster":
            w = max(1.0, float(data.get("w", data.get("rect", [0, 0, 1, 1])[2])))
            h = max(1.0, float(data.get("h", data.get("rect", [0, 0, 1, 1])[3])))
            if onion is not None:
                painter.drawRect(QRectF(0, 0, w, h))
            else:
                img = qimage_from_base64(str(data.get("image", "")))
                if not img.isNull():
                    painter.drawImage(QRectF(0, 0, w, h), img)
        elif typ == "text":
            font = object_font(data)
            fm = QFontMetricsF(font)
            tp = QPainterPath()
            tp.addText(QPointF(0, fm.ascent()), font, str(data.get("text", "")))
            if onion is not None:
                painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
            painter.drawPath(tp)
        elif typ == "symbol":
            rect = QRectF(*[float(v) for v in data.get("rect", [0, 0, 100, 100])])
            if onion is not None:
                painter.drawRect(rect)
            else:
                sym = symbols.get(str(data.get("symbol_id", "")))
                if sym:
                    for child in sym.get("objects", []):
                        draw_object_data(painter, child, symbols, 1.0, None, depth + 1)
                else:
                    painter.setPen(QPen(QColor("#ff6b6b"), 2))
                    painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
                    painter.drawRect(rect)
                    painter.drawText(QPointF(6, 18), "?")
    except Exception:
        # Никогда не оставляем QPainter с незакрытым save() внутри Qt-рендера.
        traceback.print_exc()
    finally:
        painter.restore()
        painter.setOpacity(old_opacity)


def render_symbol_to_pixmap(symbol: Dict[str, Any], symbols: Dict[str, Dict[str, Any]], size: int = 76) -> QPixmap:
    img = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(QColor(0, 0, 0, 0))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    r = objects_union_bounds(symbol.get("objects", []))
    r = r.united(QRectF(0, 0, float(symbol.get("width", r.width())), float(symbol.get("height", r.height()))))
    margin = 6.0
    scale = min((size - 2 * margin) / max(1.0, r.width()), (size - 2 * margin) / max(1.0, r.height()))
    scale = clamp(scale, 0.01, 8.0)
    tx = margin + (size - 2 * margin - r.width() * scale) / 2.0 - r.left() * scale
    ty = margin + (size - 2 * margin - r.height() * scale) / 2.0 - r.top() * scale
    p.translate(tx, ty)
    p.scale(scale, scale)
    for child in symbol.get("objects", []):
        draw_object_data(p, child, symbols, 1.0, None, 0)
    p.end()
    return QPixmap.fromImage(img)


# ---------------------------------------------------------------------------
# QGraphicsItem'ы
# ---------------------------------------------------------------------------

class ObjectItem(QGraphicsItem):
    def __init__(self, object_data: Dict[str, Any], symbols: Dict[str, Dict[str, Any]],
                 layer_id: str, layer_opacity: float = 1.0,
                 onion: Optional[Dict[str, Any]] = None):
        super().__init__()
        self.object_data = object_data
        self.symbols = symbols
        self.layer_id = layer_id
        self.layer_opacity = layer_opacity
        self.onion = onion
        self.no_export = onion is not None
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, onion is None)
        self.setAcceptedMouseButtons(
            Qt.MouseButton.NoButton if onion is not None else Qt.MouseButton.AllButtons
        )
        self.setZValue(0)

    def boundingRect(self) -> QRectF:
        return object_bounds(self.object_data).adjusted(-3, -3, 3, 3)

    def shape(self) -> QPainterPath:
        return full_transform(self.object_data).map(local_shape_path(self.object_data))

    def refresh(self) -> None:
        self.prepareGeometryChange()
        self.update()

    def paint(self, painter: QPainter, option: Any, widget: Any = None) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if self.onion is not None:
            opacity = self.layer_opacity * float(self.onion.get("alpha", 0.3))
        else:
            opacity = self.layer_opacity
        draw_object_data(
            painter, self.object_data, self.symbols,
            opacity_scale=opacity, onion=self.onion, depth=0
        )


class GridItem(QGraphicsItem):
    no_export = True

    def __init__(self, w: float, h: float, step: int):
        super().__init__()
        self.w, self.h, self.step = w, h, max(4, int(step))
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setZValue(-20000)

    def boundingRect(self) -> QRectF:
        return QRectF(0, 0, self.w, self.h)

    def paint(self, painter: QPainter, option: Any, widget: Any = None) -> None:
        minor = QPen(QColor(120, 150, 190, 38))
        major = QPen(QColor(120, 170, 220, 70))
        minor.setCosmetic(True)
        major.setCosmetic(True)
        x = 0.0
        i = 0
        while x <= self.w:
            painter.setPen(major if i % 5 == 0 else minor)
            painter.drawLine(QPointF(x, 0), QPointF(x, self.h))
            x += self.step
            i += 1
        y = 0.0
        i = 0
        while y <= self.h:
            painter.setPen(major if i % 5 == 0 else minor)
            painter.drawLine(QPointF(0, y), QPointF(self.w, y))
            y += self.step
            i += 1


class ArtboardFrameItem(QGraphicsRectItem):
    no_export = True

    def __init__(self, w: float, h: float):
        super().__init__(QRectF(0, 0, w, h))
        pen = QPen(QColor(105, 125, 155, 190), 1.0)
        pen.setCosmetic(True)
        self.setPen(pen)
        self.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setZValue(999999)


class PreviewPathItem(QGraphicsPathItem):
    no_export = True

    def __init__(self):
        super().__init__()
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setZValue(900000)


class PenPreviewItem(QGraphicsItem):
    no_export = True

    def __init__(self):
        super().__init__()
        self.nodes: List[Dict[str, Any]] = []
        self.closed = False
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setZValue(900000)

    def update_from(self, nodes: List[Dict[str, Any]], closed: bool = False) -> None:
        self.prepareGeometryChange()
        self.nodes = copy.deepcopy(nodes)
        self.closed = closed
        self.update()

    def boundingRect(self) -> QRectF:
        if not self.nodes:
            return QRectF()
        pts = []
        for n in self.nodes:
            pts.extend([QPointF(*n["p"]), QPointF(*n["in"]), QPointF(*n["out"])])
        poly = QPolygonF(pts)
        return poly.boundingRect().adjusted(-30, -30, 30, 30)

    def paint(self, painter: QPainter, option: Any, widget: Any = None) -> None:
        if not self.nodes:
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path_pen = QPen(QColor("#4cc2ff"), 1.6)
        path_pen.setStyle(Qt.PenStyle.DashLine)
        path_pen.setCosmetic(True)
        painter.setPen(path_pen)
        painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        painter.drawPath(pen_path_from_nodes(self.nodes, self.closed))
        ctrl_pen = QPen(QColor(255, 190, 90, 170), 1.0)
        ctrl_pen.setCosmetic(True)
        painter.setPen(ctrl_pen)
        for n in self.nodes:
            p = QPointF(*n["p"])
            painter.drawLine(p, QPointF(*n["in"]))
            painter.drawLine(p, QPointF(*n["out"]))
            painter.setBrush(QBrush(QColor("#ffbe5a")))
            painter.drawEllipse(QPointF(*n["in"]), 2.5, 2.5)
            painter.drawEllipse(QPointF(*n["out"]), 2.5, 2.5)
        painter.setPen(QPen(QColor("#ffffff"), 1.2))
        painter.setBrush(QBrush(QColor("#1d516b")))
        for n in self.nodes:
            painter.drawEllipse(QPointF(*n["p"]), 4.0, 4.0)


class TransformOverlay(QGraphicsItem):
    no_export = True

    def __init__(self, view: "CanvasView"):
        super().__init__()
        self.view = view
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.setZValue(1000000)

    def boundingRect(self) -> QRectF:
        return QRectF(-10000, -10000, 20000, 20000)

    def selected_items(self) -> List[ObjectItem]:
        if not self.scene():
            return []
        return [i for i in self.scene().selectedItems()
                if isinstance(i, ObjectItem) and i.onion is None]

    def selection_rect(self) -> QRectF:
        rect = QRectF()
        for item in self.selected_items():
            br = item.sceneBoundingRect()
            rect = br if rect.isNull() else rect.united(br)
        return rect

    def pivot_world(self) -> Optional[QPointF]:
        items = self.selected_items()
        if len(items) != 1:
            r = self.selection_rect()
            return r.center() if not r.isNull() else None
        d = items[0].object_data
        return full_transform(d).map(QPointF(float(d.get("pivot_x", 0)), float(d.get("pivot_y", 0))))

    def _size(self) -> float:
        zoom = abs(self.view.transform().m11()) or 1.0
        return clamp(9.0 / zoom, 3.0, 36.0)

    def handle_rects(self) -> Dict[str, QRectF]:
        rect = self.selection_rect()
        if rect.isNull():
            return {}
        s = self._size()
        return {
            name: QRectF(pt.x() - s / 2, pt.y() - s / 2, s, s)
            for name, pt in ((n, handle_point(rect, n)) for n in ("nw", "n", "ne", "e", "se", "s", "sw", "w"))
        }

    def rotation_rect(self) -> QRectF:
        rect = self.selection_rect()
        if rect.isNull():
            return QRectF()
        s = self._size()
        dist = 28.0 / (abs(self.view.transform().m11()) or 1.0)
        return QRectF(rect.center().x() - s / 2, rect.top() - dist - s / 2, s, s)

    def pivot_rect(self) -> QRectF:
        p = self.pivot_world()
        if p is None:
            return QRectF()
        s = self._size() * 1.5
        return QRectF(p.x() - s / 2, p.y() - s / 2, s, s)

    def hit_handle(self, pos: QPointF) -> Optional[str]:
        if self.view.tool != "transform" or len(self.selected_items()) != 1:
            return None
        tol = self._size() * 0.8
        for name in ("rot", "pivot"):
            r = self.rotation_rect() if name == "rot" else self.pivot_rect()
            if not r.isNull() and r.adjusted(-tol, -tol, tol, tol).contains(pos):
                return name
        for name, r in self.handle_rects().items():
            if r.adjusted(-tol, -tol, tol, tol).contains(pos):
                return name
        return None

    def paint(self, painter: QPainter, option: Any, widget: Any = None) -> None:
        if self.view.tool not in ("select", "transform"):
            return
        rect = self.selection_rect()
        if rect.isNull():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#4cc2ff"), 1.2)
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        painter.drawRect(rect)
        if self.view.tool != "transform":
            return
        s = self._size()
        for r in self.handle_rects().values():
            painter.setBrush(QBrush(QColor("#1d516b")))
            painter.setPen(QPen(QColor("#9be3ff"), 1.0))
            painter.drawRect(r)
        rr = self.rotation_rect()
        if not rr.isNull():
            painter.setPen(QPen(QColor("#4cc2ff"), 1.0))
            painter.drawLine(QPointF(rect.center().x(), rect.top()), rr.center())
            painter.setBrush(QBrush(QColor("#4cc2ff")))
            painter.drawEllipse(rr)
        pr = self.pivot_rect()
        if not pr.isNull() and len(self.selected_items()) == 1:
            c = pr.center()
            painter.setPen(QPen(QColor("#ffbe5a"), 1.4))
            painter.drawLine(QPointF(c.x() - s, c.y()), QPointF(c.x() + s, c.y()))
            painter.drawLine(QPointF(c.x(), c.y() - s), QPointF(c.x(), c.y() + s))
            painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
            painter.drawEllipse(c, s * 0.55, s * 0.55)


# ---------------------------------------------------------------------------
# Сцена и холст
# ---------------------------------------------------------------------------

class CanvasScene(QGraphicsScene):
    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.window = window
        self.overlay: Optional[TransformOverlay] = None
        self.grid_item: Optional[GridItem] = None
        self.artboard_frame: Optional[ArtboardFrameItem] = None
        self.setSceneRect(0, 0, 1280, 720)
        self.selectionChanged.connect(self.window.on_scene_selection_changed)

    def refresh_overlay(self) -> None:
        if self.overlay is not None:
            self.overlay.update()


class CanvasView(QGraphicsView):
    cursor_moved = pyqtSignal(QPointF)
    zoom_changed = pyqtSignal(int)

    def __init__(self, scene: CanvasScene, window: "MainWindow"):
        super().__init__(scene, window)
        self.window = window
        self.tool = "select"
        self.zoom = 100
        self.rubber_band = QRubberBand(QRubberBand.Shape.Rectangle, self)
        self.rubber_origin = QPoint()
        self.rubber_additive = False
        self.drag_state: Optional[Dict[str, Any]] = None
        self.pan_start: Optional[QPoint] = None
        self.pan_h = 0
        self.pan_v = 0

        self.stroke_points: List[QPointF] = []
        self.stroke_tool = ""
        self.shape_start: Optional[QPointF] = None
        self.shape_current: Optional[QPointF] = None
        self.polygon_points: List[QPointF] = []
        self.pen_nodes: List[Dict[str, Any]] = []
        self.pen_closed = False
        self.dragging_pen_node = False
        self.dragging_shape = False
        self.dragging_stroke = False
        self.dragging_playhead = False
        self.preview_item: Optional[QGraphicsItem] = None

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing |
            QPainter.RenderHint.SmoothPixmapTransform |
            QPainter.RenderHint.TextAntialiasing
        )
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.BoundingRectViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setBackgroundBrush(QBrush(QColor("#10141b")))
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setInteractive(True)
        self.setCursor(QCursor_arrow())
        self.cursor_moved.connect(self.window.on_cursor_moved)
        self.zoom_changed.connect(self.window.on_zoom_changed)

    def set_zoom(self, percent: int) -> None:
        percent = int(clamp(int(percent), 10, 800))
        if percent == self.zoom and abs(self.transform().m11() - percent / 100.0) < 0.001:
            return
        self.zoom = percent
        self.resetTransform()
        self.scale(percent / 100.0, percent / 100.0)
        self.scene().refresh_overlay()
        self.zoom_changed.emit(percent)

    def fit_to_window(self) -> None:
        r = self.scene().sceneRect()
        vw, vh = max(1, self.viewport().width()), max(1, self.viewport().height())
        z = min((vw - 48) / max(1.0, r.width()), (vh - 48) / max(1.0, r.height())) * 100.0
        self.set_zoom(int(clamp(z, 10, 400)))
        self.centerOn(r.center())

    def set_tool(self, tool: str) -> None:
        self.cancel_current_path()
        self.tool = tool
        if tool == "transform":
            self.setCursor(QCursor(Qt.CursorShape.SizeAllCursor))
        elif tool == "text":
            self.setCursor(QCursor(Qt.CursorShape.IBeamCursor))
        elif tool in ("select", "fill"):
            self.setCursor(QCursor(Qt.CursorShape.ArrowCursor))
        else:
            self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
        self.scene().refresh_overlay()

    def snap_point(self, p: QPointF) -> QPointF:
        grid = self.window.project.get("grid", {})
        if not grid.get("enabled", False):
            return p
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.AltModifier:
            return p
        step = max(4, int(grid.get("size", 32)))
        return QPointF(round(p.x() / step) * step, round(p.y() / step) * step)

    def reset_preview(self) -> None:
        if self.preview_item is not None and self.preview_item.scene() is self.scene():
            self.scene().removeItem(self.preview_item)
        self.preview_item = None

    def cancel_current_path(self) -> None:
        self.pen_nodes = []
        self.polygon_points = []
        self.pen_closed = False
        self.dragging_pen_node = False
        self.dragging_shape = False
        self.dragging_stroke = False
        self.shape_start = None
        self.shape_current = None
        self.stroke_points = []
        self.reset_preview()
        self.rubber_band.hide()

    def ensure_path_preview(self) -> PreviewPathItem:
        if not isinstance(self.preview_item, PreviewPathItem):
            self.reset_preview()
            item = PreviewPathItem()
            self.scene().addItem(item)
            self.preview_item = item
        return self.preview_item  # type: ignore[return-value]

    def ensure_pen_preview(self) -> PenPreviewItem:
        if not isinstance(self.preview_item, PenPreviewItem):
            self.reset_preview()
            item = PenPreviewItem()
            self.scene().addItem(item)
            self.preview_item = item
        return self.preview_item  # type: ignore[return-value]

    def item_at(self, pos: QPointF) -> Optional[ObjectItem]:
        items = [i for i in self.scene().items() if isinstance(i, ObjectItem) and i.onion is None]
        for item in sorted(items, key=lambda i: i.zValue(), reverse=True):
            layer = self.window.layer_by_id(item.layer_id)
            if layer and layer.get("locked", False):
                continue
            if item.sceneBoundingRect().contains(pos) and item.shape().contains(pos):
                return item
        return None

    def constrain_point(self, start: QPointF, end: QPointF, tool: str, shift: bool) -> QPointF:
        if not shift:
            return end
        dx, dy = end.x() - start.x(), end.y() - start.y()
        if tool == "line":
            angle = math.atan2(dy, dx)
            snap = round(angle / (math.pi / 4.0)) * (math.pi / 4.0)
            length = math.hypot(dx, dy)
            return QPointF(start.x() + math.cos(snap) * length, start.y() + math.sin(snap) * length)
        s = max(abs(dx), abs(dy))
        return QPointF(start.x() + (s if dx >= 0 else -s), start.y() + (s if dy >= 0 else -s))

    def update_shape_preview(self, end: QPointF) -> None:
        if self.shape_start is None:
            return
        item = self.ensure_path_preview()
        start = self.shape_start
        path = QPainterPath()
        if self.tool == "rect":
            path.addRect(QRectF(start, end).normalized())
        elif self.tool == "ellipse":
            path.addEllipse(QRectF(start, end).normalized())
        elif self.tool == "line":
            path.moveTo(start)
            path.lineTo(end)
        item.setPath(path)
        style = self.window.tool_style
        pen = QPen(qcolor(style.get("stroke", "#EAF3FF"), style.get("opacity", 1.0)),
                   max(0.5, float(style.get("stroke_width", 4.0))))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        item.setPen(pen)
        if self.tool in ("rect", "ellipse"):
            item.setBrush(QBrush(qcolor(style.get("fill", "#4CC2FF"), style.get("opacity", 1.0))))
        else:
            item.setBrush(QBrush(Qt.BrushStyle.NoBrush))

    def update_polygon_preview(self, cursor: Optional[QPointF] = None) -> None:
        item = self.ensure_path_preview()
        pts = list(self.polygon_points)
        if cursor is not None:
            pts.append(cursor)
        path = QPainterPath()
        if pts:
            path.addPolygon(QPolygonF(pts))
            if len(pts) >= 3:
                path.closeSubpath()
        item.setPath(path)
        style = self.window.tool_style
        item.setPen(QPen(qcolor(style.get("stroke", "#EAF3FF"), style.get("opacity", 1.0)),
                         max(0.5, float(style.get("stroke_width", 4.0)))))
        item.setBrush(QBrush(qcolor(style.get("fill", "#4CC2FF"), style.get("opacity", 1.0))))

    def update_brush_preview(self) -> None:
        item = self.ensure_path_preview()
        path = QPainterPath()
        if self.stroke_points:
            path.moveTo(self.stroke_points[0])
            for p in self.stroke_points[1:]:
                path.lineTo(p)
        item.setPath(path)
        style = self.window.tool_style
        if self.stroke_tool == "eraser":
            pen = QPen(QColor(255, 110, 110, 210), max(6.0, float(style.get("stroke_width", 4.0)) * 2.2))
            pen.setStyle(Qt.PenStyle.DashLine)
        else:
            pen = QPen(qcolor(style.get("stroke", "#EAF3FF"), style.get("opacity", 1.0)),
                       max(0.5, float(style.get("stroke_width", 4.0))))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        item.setPen(pen)
        item.setBrush(QBrush(Qt.BrushStyle.NoBrush))

    def update_pen_preview(self) -> None:
        item = self.ensure_pen_preview()
        item.update_from(self.pen_nodes, self.pen_closed)

    def finish_current_path(self, closed: bool = False) -> None:
        obj: Optional[Dict[str, Any]] = None
        if self.tool == "pen" and len(self.pen_nodes) >= 2:
            obj = pen_object_from_nodes(self.pen_nodes, closed, self.window.tool_style)
        elif self.tool == "polygon" and len(self.polygon_points) >= 3:
            obj = polygon_object_from_points(self.polygon_points, self.window.tool_style)
        if obj is not None:
            self.window.add_object(obj)
            self.window.show_status("Объект создан", 1800)
        self.pen_nodes = []
        self.polygon_points = []
        self.pen_closed = False
        self.dragging_pen_node = False
        self.reset_preview()

    def mousePressEvent(self, event: Any) -> None:
        pos = self.mapToScene(event.position().toPoint())
        if event.button() == Qt.MouseButton.MiddleButton:
            self.pan_start = event.position().toPoint()
            self.pan_h = self.horizontalScrollBar().value()
            self.pan_v = self.verticalScrollBar().value()
            self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))
            event.accept()
            return
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel_current_path()
            event.accept()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return

        if self.tool in ("select", "transform"):
            self.handle_selection_press(event, pos)
            event.accept()
            return

        if not self.window.can_edit_active_layer():
            event.accept()
            return
        pos = self.snap_point(pos)
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

        if self.tool in ("brush", "eraser"):
            self.dragging_stroke = True
            self.stroke_tool = self.tool
            self.stroke_points = [pos]
            self.update_brush_preview()
        elif self.tool in ("rect", "ellipse", "line"):
            self.dragging_shape = True
            self.shape_start = pos
            self.shape_current = pos
            self.update_shape_preview(pos)
        elif self.tool == "polygon":
            last = self.polygon_points[-1] if self.polygon_points else pos
            p = self.constrain_point(last, pos, "line", shift) if self.polygon_points else pos
            self.polygon_points.append(p)
            self.update_polygon_preview(p)
        elif self.tool == "pen":
            if len(self.pen_nodes) >= 3:
                first = QPointF(*self.pen_nodes[0]["p"])
                if (pos - first).manhattanLength() <= 10 / (abs(self.transform().m11()) or 1.0):
                    self.finish_current_path(True)
                    event.accept()
                    return
            node = {"p": (pos.x(), pos.y()), "in": (pos.x(), pos.y()), "out": (pos.x(), pos.y())}
            self.pen_nodes.append(node)
            self.dragging_pen_node = True
            self.update_pen_preview()
        elif self.tool == "fill":
            self.window.fill_object_at(pos)
        elif self.tool == "text":
            text, ok = QInputDialog.getText(self, "Текст", "Введите текст:")
            if ok and text.strip():
                obj = text_object_from_string(text, pos, self.window.tool_style)
                self.window.add_object(obj)
        event.accept()

    def mouseMoveEvent(self, event: Any) -> None:
        pos = self.mapToScene(event.position().toPoint())
        self.cursor_moved.emit(pos)
        if self.pan_start is not None:
            cur = event.position().toPoint()
            self.horizontalScrollBar().setValue(self.pan_h - (cur.x() - self.pan_start.x()))
            self.verticalScrollBar().setValue(self.pan_v - (cur.y() - self.pan_start.y()))
            event.accept()
            return
        if self.drag_state:
            self.handle_drag_move(pos, event)
            event.accept()
            return
        if self.dragging_playhead:
            event.accept()
            return
        if self.rubber_band.isVisible():
            rect = QRect(self.rubber_origin, event.position().toPoint()).normalized()
            self.rubber_band.setGeometry(rect)
            event.accept()
            return

        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        if self.dragging_stroke:
            p = self.snap_point(pos)
            if not self.stroke_points or (p - self.stroke_points[-1]).manhattanLength() > 0.8:
                self.stroke_points.append(p)
                self.update_brush_preview()
            event.accept()
            return
        if self.dragging_shape and self.shape_start is not None:
            self.shape_current = self.constrain_point(self.shape_start, self.snap_point(pos), self.tool, shift)
            self.update_shape_preview(self.shape_current)
            event.accept()
            return
        if self.tool == "polygon" and self.polygon_points:
            self.update_polygon_preview(self.constrain_point(self.polygon_points[-1], self.snap_point(pos), "line", shift))
        if self.tool == "pen" and self.dragging_pen_node and self.pen_nodes:
            p = self.snap_point(pos)
            node = self.pen_nodes[-1]
            anchor = QPointF(*node["p"])
            node["out"] = (p.x(), p.y())
            node["in"] = (2 * anchor.x() - p.x(), 2 * anchor.y() - p.y())
            self.update_pen_preview()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        pos = self.mapToScene(event.position().toPoint())
        if event.button() == Qt.MouseButton.MiddleButton:
            self.pan_start = None
            self.setCursor(QCursor(Qt.CursorShape.ArrowCursor) if self.tool in ("select", "fill")
                           else QCursor(Qt.CursorShape.CrossCursor))
            event.accept()
            return
        if self.drag_state:
            self.handle_drag_release()
            event.accept()
            return
        if self.rubber_band.isVisible():
            self.finish_rubber_band(event)
            event.accept()
            return
        if self.dragging_stroke:
            self.dragging_stroke = False
            if self.stroke_tool == "brush":
                obj = raster_stroke_object(
                    self.stroke_points,
                    self.window.tool_style.get("stroke", "#EAF3FF"),
                    float(self.window.tool_style.get("stroke_width", 4.0)),
                    float(self.window.tool_style.get("opacity", 1.0)),
                )
                self.window.add_object(obj)
            else:
                width = max(8.0, float(self.window.tool_style.get("stroke_width", 4.0)) * 2.4)
                self.window.apply_eraser(self.stroke_points, width)
            self.stroke_points = []
            self.reset_preview()
            event.accept()
            return
        if self.dragging_shape and self.shape_start is not None:
            self.dragging_shape = False
            end = self.shape_current or pos
            obj = shape_object_from_points(self.tool, [self.shape_start, end], self.window.tool_style)
            if obj is not None:
                self.window.add_object(obj)
            self.shape_start = None
            self.shape_current = None
            self.reset_preview()
            event.accept()
            return
        if self.tool == "pen" and self.dragging_pen_node:
            self.dragging_pen_node = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: Any) -> None:
        if self.tool == "polygon" and len(self.polygon_points) >= 3:
            if len(self.polygon_points) >= 2 and (self.polygon_points[-1] - self.polygon_points[-2]).manhattanLength() < 6:
                self.polygon_points.pop()
            self.finish_current_path()
            event.accept()
            return
        if self.tool == "pen" and len(self.pen_nodes) >= 2:
            if len(self.pen_nodes) >= 2:
                a = QPointF(*self.pen_nodes[-1]["p"])
                b = QPointF(*self.pen_nodes[-2]["p"])
                if (a - b).manhattanLength() < 6:
                    self.pen_nodes.pop()
            self.finish_current_path(False)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event: Any) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and (self.tool in ("pen", "polygon")):
            self.finish_current_path(False)
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            self.cancel_current_path()
            self.window.show_status("Построение отменено", 1500)
            event.accept()
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event: Any) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1.0 / 1.15
            self.set_zoom(int(clamp(self.zoom * factor, 10, 800)))
            event.accept()
        else:
            super().wheelEvent(event)

    def dragEnterEvent(self, event: Any) -> None:
        if event.mimeData().hasFormat(SYMBOL_MIME):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event: Any) -> None:
        if event.mimeData().hasFormat(SYMBOL_MIME):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: Any) -> None:
        md = event.mimeData()
        if md.hasFormat(SYMBOL_MIME):
            sid = bytes(md.data(SYMBOL_MIME)).decode("utf-8", errors="ignore")
            pos = self.snap_point(self.mapToScene(event.position().toPoint()))
            self.window.place_symbol(sid, pos)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    # ---- выделение и трансформация -------------------------------------

    def handle_selection_press(self, event: Any, pos: QPointF) -> None:
        additive = bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier))
        overlay = self.scene().overlay
        handle = overlay.hit_handle(pos) if overlay is not None else None
        selected = [i for i in self.scene().selectedItems() if isinstance(i, ObjectItem) and i.onion is None]
        if handle and len(selected) == 1:
            self.window.push_history()
            item = selected[0]
            start = copy.deepcopy(item.object_data)
            state: Dict[str, Any] = {
                "mode": "transform", "handle": handle, "items": [(item, start)],
                "primary": item, "primary_start": start, "start_scene": pos, "changed": False,
            }
            tr = full_transform(start)
            if handle == "rot":
                pivot = tr.map(QPointF(float(start.get("pivot_x", 0)), float(start.get("pivot_y", 0))))
                state["pivot_world"] = pivot
                state["start_rotation"] = float(start.get("rotation", 0.0))
                state["start_angle"] = math.degrees(math.atan2(pos.y() - pivot.y(), pos.x() - pivot.x()))
            elif handle == "pivot":
                state["origin_world"] = tr.map(QPointF(0, 0))
                state["inverse"] = tr.inverted()[0]
            else:
                rect = local_bounds(start)
                state["full0"] = tr
                state["inverse"] = tr.inverted()[0]
                state["local_rect"] = rect
                state["pivot_local"] = QPointF(float(start.get("pivot_x", 0)), float(start.get("pivot_y", 0)))
                state["dragged_local"] = handle_point(rect, handle)
                state["anchor_local"] = handle_point(rect, opposite_handle(handle))
                state["anchor_world"] = tr.map(state["anchor_local"])
            self.drag_state = state
            return

        item = self.item_at(pos)
        if item is not None:
            if additive:
                item.setSelected(not item.isSelected())
            elif not item.isSelected():
                self.scene().clearSelection()
                item.setSelected(True)
            selected = [i for i in self.scene().selectedItems() if isinstance(i, ObjectItem) and i.onion is None]
            if selected:
                self.window.push_history()
                self.drag_state = {
                    "mode": "move", "start_scene": pos, "changed": False,
                    "items": [(i, copy.deepcopy(i.object_data)) for i in selected],
                }
            return

        if not additive:
            self.scene().clearSelection()
        self.rubber_origin = event.position().toPoint()
        self.rubber_additive = additive
        self.rubber_band.setGeometry(QRect(self.rubber_origin, QSize()))
        self.rubber_band.show()

    def finish_rubber_band(self, event: Any) -> None:
        rect_view = self.rubber_band.geometry().normalized()
        self.rubber_band.hide()
        p1 = self.mapToScene(rect_view.topLeft())
        p2 = self.mapToScene(rect_view.bottomRight())
        scene_rect = QRectF(
            min(p1.x(), p2.x()), min(p1.y(), p2.y()),
            abs(p2.x() - p1.x()), abs(p2.y() - p1.y())
        )
        if not self.rubber_additive:
            self.scene().clearSelection()
        for item in self.scene().items():
            if not isinstance(item, ObjectItem) or item.onion is not None:
                continue
            layer = self.window.layer_by_id(item.layer_id)
            if layer and layer.get("locked", False):
                continue
            if item.sceneBoundingRect().intersects(scene_rect):
                item.setSelected(True)
        self.scene().refresh_overlay()

    def handle_drag_move(self, pos: QPointF, event: Any) -> None:
        state = self.drag_state
        if not state:
            return
        state["changed"] = True
        if state["mode"] == "move":
            dx = pos.x() - state["start_scene"].x()
            dy = pos.y() - state["start_scene"].y()
            for item, start in state["items"]:
                item.object_data["x"] = float(start.get("x", 0.0)) + dx
                item.object_data["y"] = float(start.get("y", 0.0)) + dy
                item.refresh()
            self.scene().refresh_overlay()
            return

        item = state["primary"]
        start = state["primary_start"]
        handle = state["handle"]
        if handle == "rot":
            pivot = state["pivot_world"]
            angle = math.degrees(math.atan2(pos.y() - pivot.y(), pos.x() - pivot.x()))
            delta = angle - state["start_angle"]
            rotation = state["start_rotation"] + delta
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                rotation = round(rotation / 15.0) * 15.0
            item.object_data["rotation"] = rotation
        elif handle == "pivot":
            local = state["inverse"].map(pos)
            candidate = copy.deepcopy(start)
            set_pivot_keep_visual(candidate, local.x(), local.y())
            item.object_data.clear()
            item.object_data.update(candidate)
        else:
            p_local = state["inverse"].map(pos)
            pivot = state["pivot_local"]
            dragged = state["dragged_local"]
            sx = float(start.get("scale_x", 1.0))
            sy = float(start.get("scale_y", 1.0))
            if "e" in handle or "w" in handle:
                denom = dragged.x() - pivot.x()
                ratio = (p_local.x() - pivot.x()) / denom if abs(denom) > 0.001 else 1.0
                sx = float(start.get("scale_x", 1.0)) * clamp(ratio, 0.05, 20.0)
                sx = math.copysign(clamp(abs(sx), 0.05, 30.0), sx or 1.0)
            if "n" in handle or "s" in handle:
                denom = dragged.y() - pivot.y()
                ratio = (p_local.y() - pivot.y()) / denom if abs(denom) > 0.001 else 1.0
                sy = float(start.get("scale_y", 1.0)) * clamp(ratio, 0.05, 20.0)
                sy = math.copysign(clamp(abs(sy), 0.05, 30.0), sy or 1.0)
            candidate = copy.deepcopy(start)
            candidate["scale_x"], candidate["scale_y"] = sx, sy
            after_anchor = full_transform(candidate).map(state["anchor_local"])
            candidate["x"] = float(candidate.get("x", 0.0)) + state["anchor_world"].x() - after_anchor.x()
            candidate["y"] = float(candidate.get("y", 0.0)) + state["anchor_world"].y() - after_anchor.y()
            item.object_data.clear()
            item.object_data.update(candidate)
        item.refresh()
        self.scene().refresh_overlay()

    def handle_drag_release(self) -> None:
        state = self.drag_state
        self.drag_state = None
        if not state:
            return
        if state.get("changed"):
            items = [pair[0] for pair in state["items"]]
            self.window.commit_items(items)
            self.window.properties_panel.refresh_selection(items)
        else:
            self.window.history.discard_last()
            self.window.update_actions()


def QCursor_arrow():  # небольшая обёртка, чтобы не создавать QCursor до QApplication
    from PyQt6.QtGui import QCursor
    return QCursor(Qt.CursorShape.ArrowCursor)


def QCursor(shape: Qt.CursorShape):  # локальная фабрика QCursor
    from PyQt6.QtGui import QCursor as _QCursor
    return _QCursor(shape)


# ---------------------------------------------------------------------------
# Панель свойств
# ---------------------------------------------------------------------------

class ColorButton(QPushButton):
    colorChanged = pyqtSignal(str)

    def __init__(self, color: str = "#FFFFFF", include_alpha: bool = False, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self._color = color
        self.include_alpha = include_alpha
        self.setMinimumHeight(28)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.clicked.connect(self.choose_color)
        self.set_color(color)

    def color(self) -> str:
        return self._color

    def set_color(self, color: str) -> None:
        self._color = str(color or "#FFFFFF")
        c = qcolor(self._color, 1.0)
        self.setText(self._color.upper())
        self.setStyleSheet(
            f"QPushButton {{ background-color: {css_color(c)}; color: {contrast_text(c)}; "
            f"border: 1px solid #4a566c; border-radius: 4px; font-weight: 600; }} "
            f"QPushButton:hover {{ border-color: #4cc2ff; }}"
        )

    def choose_color(self) -> None:
        dlg = QColorDialog(qcolor(self._color, 1.0), self)
        if self.include_alpha:
            dlg.setOption(QColorDialog.ColorDialogOption.ShowAlphaChannel, True)
        if dlg.exec():
            c = dlg.currentColor()
            self.set_color(qcolor_to_hex(c, self.include_alpha))
            self.colorChanged.emit(self._color)


class PropertiesPanel(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.window = window
        self._updating = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(8, 8, 8, 8)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

        # Документ
        doc = QGroupBox("Документ")
        f = QFormLayout(doc)
        self.width_spin = self._spin(16, 8192, 0, 10)
        self.height_spin = self._spin(16, 8192, 0, 10)
        self.fps_spin = self._spin(1.0, 120.0, 2, 1.0)
        self.frames_spin = self._spin(1, 6000, 0, 1)
        self.background_btn = ColorButton("#FFFFFFFF", True)
        self.grid_check = QCheckBox("Показать сетку")
        self.grid_size_spin = self._spin(4, 512, 0, 4)
        f.addRow("Ширина", self.width_spin)
        f.addRow("Высота", self.height_spin)
        f.addRow("FPS", self.fps_spin)
        f.addRow("Кадров", self.frames_spin)
        f.addRow("Фон", self.background_btn)
        f.addRow("", self.grid_check)
        f.addRow("Шаг сетки", self.grid_size_spin)
        layout.addWidget(doc)

        self.width_spin.valueChanged.connect(self._stage_size_changed)
        self.height_spin.valueChanged.connect(self._stage_size_changed)
        self.width_spin.editingFinished.connect(self.window.flush_continuous_edit)
        self.height_spin.editingFinished.connect(self.window.flush_continuous_edit)
        self.fps_spin.valueChanged.connect(lambda v: self.window.set_fps(float(v), continuous=True))
        self.fps_spin.editingFinished.connect(self.window.flush_continuous_edit)
        self.frames_spin.valueChanged.connect(lambda v: self.window.set_frame_count(int(v), continuous=True))
        self.frames_spin.editingFinished.connect(self.window.flush_continuous_edit)
        self.background_btn.colorChanged.connect(self.window.set_background)
        self.grid_check.toggled.connect(self.window.set_grid_enabled)
        self.grid_size_spin.valueChanged.connect(lambda v: self.window.set_grid_size(int(v), continuous=True))
        self.grid_size_spin.editingFinished.connect(self.window.flush_continuous_edit)

        # Инструмент
        tool = QGroupBox("Стиль инструмента")
        tf = QFormLayout(tool)
        self.tool_fill_btn = ColorButton("#4CC2FF")
        self.tool_stroke_btn = ColorButton("#EAF3FF")
        self.tool_width_spin = self._spin(0.0, 200.0, 2, 1.0)
        self.tool_opacity_spin = self._spin(0.0, 1.0, 2, 0.05)
        tf.addRow("Заливка", self.tool_fill_btn)
        tf.addRow("Обводка", self.tool_stroke_btn)
        tf.addRow("Толщина", self.tool_width_spin)
        tf.addRow("Прозрачность", self.tool_opacity_spin)
        layout.addWidget(tool)
        self.tool_fill_btn.colorChanged.connect(lambda c: self.window.set_tool_style({"fill": c}))
        self.tool_stroke_btn.colorChanged.connect(lambda c: self.window.set_tool_style({"stroke": c}))
        self.tool_width_spin.valueChanged.connect(lambda v: self.window.set_tool_style({"stroke_width": float(v)}))
        self.tool_opacity_spin.valueChanged.connect(lambda v: self.window.set_tool_style({"opacity": float(v)}))

        # Кадр и tween
        frame_group = QGroupBox("Кадр и интерполяция")
        ff = QFormLayout(frame_group)
        self.frame_info_label = QLabel("Кадр 1")
        self.tween_combo = QComboBox()
        self.tween_combo.addItem("Без tween", "none")
        self.tween_combo.addItem("Motion Tween", "motion")
        self.tween_combo.addItem("Classic Tween", "classic")
        self.frame_ease_spin = self._spin(-1.0, 1.0, 2, 0.1)
        ff.addRow("Состояние", self.frame_info_label)
        ff.addRow("Тип tween", self.tween_combo)
        ff.addRow("Easing", self.frame_ease_spin)
        layout.addWidget(frame_group)
        self.tween_combo.currentIndexChanged.connect(self._tween_changed)
        self.frame_ease_spin.valueChanged.connect(lambda v: self.window.set_ease(float(v), continuous=True))
        self.frame_ease_spin.editingFinished.connect(self.window.flush_continuous_edit)

        # Выделенный объект
        self.object_group = QGroupBox("Выделенный объект")
        of = QFormLayout(self.object_group)
        self.object_info_label = QLabel("Нет выделения")
        self.obj_fill_btn = ColorButton("#4CC2FF")
        self.obj_stroke_btn = ColorButton("#EAF3FF")
        self.obj_width_spin = self._spin(0.0, 200.0, 2, 1.0)
        self.obj_opacity_spin = self._spin(0.0, 1.0, 2, 0.05)
        self.obj_x_spin = self._spin(-100000.0, 100000.0, 2, 1.0)
        self.obj_y_spin = self._spin(-100000.0, 100000.0, 2, 1.0)
        self.obj_rotation_spin = self._spin(-3600.0, 3600.0, 2, 1.0)
        self.obj_scale_x_spin = self._spin(-30.0, 30.0, 3, 0.05)
        self.obj_scale_y_spin = self._spin(-30.0, 30.0, 3, 0.05)
        self.obj_pivot_x_spin = self._spin(-100000.0, 100000.0, 2, 1.0)
        self.obj_pivot_y_spin = self._spin(-100000.0, 100000.0, 2, 1.0)
        self.obj_text_edit = QLineEdit()
        self.obj_font_size_spin = self._spin(4.0, 400.0, 1, 1.0)
        of.addRow("Объект", self.object_info_label)
        of.addRow("Заливка", self.obj_fill_btn)
        of.addRow("Обводка", self.obj_stroke_btn)
        of.addRow("Толщина", self.obj_width_spin)
        of.addRow("Прозрачность", self.obj_opacity_spin)
        of.addRow("X", self.obj_x_spin)
        of.addRow("Y", self.obj_y_spin)
        of.addRow("Поворот °", self.obj_rotation_spin)
        of.addRow("Масштаб X", self.obj_scale_x_spin)
        of.addRow("Масштаб Y", self.obj_scale_y_spin)
        of.addRow("Pivot X", self.obj_pivot_x_spin)
        of.addRow("Pivot Y", self.obj_pivot_y_spin)
        of.addRow("Текст", self.obj_text_edit)
        of.addRow("Размер шрифта", self.obj_font_size_spin)
        layout.addWidget(self.object_group)

        self.obj_fill_btn.colorChanged.connect(lambda c: self.window.update_selected_objects({"fill": c}, False))
        self.obj_stroke_btn.colorChanged.connect(lambda c: self.window.update_selected_objects({"stroke": c}, False))
        self.obj_width_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"stroke_width": float(v)}, True))
        self.obj_opacity_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"opacity": float(v)}, True))
        self.obj_x_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"x": float(v)}, True))
        self.obj_y_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"y": float(v)}, True))
        self.obj_rotation_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"rotation": float(v)}, True))
        self.obj_scale_x_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"scale_x": float(v)}, True))
        self.obj_scale_y_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"scale_y": float(v)}, True))
        self.obj_pivot_x_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"pivot_x": float(v)}, True))
        self.obj_pivot_y_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"pivot_y": float(v)}, True))
        self.obj_text_edit.textChanged.connect(lambda v: self.window.update_selected_objects({"text": v}, True))
        self.obj_font_size_spin.valueChanged.connect(lambda v: self.window.update_selected_objects({"font_size": float(v)}, True))
        for w in self._object_spins():
            w.editingFinished.connect(self.window.flush_continuous_edit)
        self.obj_text_edit.editingFinished.connect(self.window.flush_continuous_edit)
        layout.addStretch(1)

    def _spin(self, lo: float, hi: float, decimals: int, step: float) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setRange(float(lo), float(hi))
        s.setDecimals(decimals)
        s.setSingleStep(float(step))
        s.setKeyboardTracking(False)
        return s

    def _object_spins(self) -> List[QDoubleSpinBox]:
        return [
            self.obj_width_spin, self.obj_opacity_spin, self.obj_x_spin, self.obj_y_spin,
            self.obj_rotation_spin, self.obj_scale_x_spin, self.obj_scale_y_spin,
            self.obj_pivot_x_spin, self.obj_pivot_y_spin, self.obj_font_size_spin,
        ]

    def _stage_size_changed(self, _value: float) -> None:
        if self._updating:
            return
        self.window.set_stage_size(int(self.width_spin.value()), int(self.height_spin.value()), continuous=True)

    def _tween_changed(self, _index: int) -> None:
        if self._updating:
            return
        self.window.set_tween(str(self.tween_combo.currentData()))

    def refresh_all(self) -> None:
        self.refresh_document()
        self.refresh_tool_style()
        self.refresh_frame_info()
        self.refresh_selection(self.window.selected_object_items())

    def refresh_document(self) -> None:
        p = self.window.project
        self._updating = True
        for w, v in (
            (self.width_spin, p["width"]), (self.height_spin, p["height"]),
            (self.fps_spin, p["fps"]), (self.frames_spin, p["frame_count"]),
            (self.grid_size_spin, p["grid"]["size"]),
        ):
            with QSignalBlocker(w):
                w.setValue(float(v))
        self.background_btn.set_color(p["background"] if len(str(p["background"])) >= 7 else "#FFFFFFFF")
        with QSignalBlocker(self.grid_check):
            self.grid_check.setChecked(bool(p["grid"]["enabled"]))
        self._updating = False

    def refresh_tool_style(self) -> None:
        s = self.window.tool_style
        self._updating = True
        self.tool_fill_btn.set_color(s["fill"])
        self.tool_stroke_btn.set_color(s["stroke"])
        for w, key in ((self.tool_width_spin, "stroke_width"), (self.tool_opacity_spin, "opacity")):
            with QSignalBlocker(w):
                w.setValue(float(s[key]))
        self._updating = False

    def refresh_frame_info(self) -> None:
        p = self.window.project
        layer = self.window.active_layer()
        idx, frame = previous_keyframe(layer, self.window.current_frame)
        exact = layer["frames"].get(str(self.window.current_frame))
        kind = "ключевой" if exact and exact["kind"] == "key" else ("пустой ключевой" if exact else "обычный")
        self.frame_info_label.setText(f"Кадр {self.window.current_frame + 1}/{p['frame_count']} · {kind}")
        self._updating = True
        tween = frame.get("tween", "none") if frame else "none"
        ci = self.tween_combo.findData(tween)
        with QSignalBlocker(self.tween_combo):
            self.tween_combo.setCurrentIndex(max(0, ci))
        with QSignalBlocker(self.frame_ease_spin):
            self.frame_ease_spin.setValue(float(frame.get("ease", 0.0)) if frame else 0.0)
        self._updating = False

    def refresh_selection(self, items: List[ObjectItem]) -> None:
        self._updating = True
        self.object_group.setEnabled(bool(items))
        if not items:
            self.object_info_label.setText("Нет выделения")
        else:
            d = items[0].object_data
            suffix = f" · выбрано {len(items)}" if len(items) > 1 else ""
            self.object_info_label.setText(f"{d.get('name', d.get('type', ''))}{suffix}")
            self.obj_fill_btn.set_color(d.get("fill", "#00000000"))
            self.obj_stroke_btn.set_color(d.get("stroke", "#FFFFFF"))
            values = {
                self.obj_width_spin: d.get("stroke_width", 2.0),
                self.obj_opacity_spin: d.get("opacity", 1.0),
                self.obj_x_spin: d.get("x", 0.0),
                self.obj_y_spin: d.get("y", 0.0),
                self.obj_rotation_spin: d.get("rotation", 0.0),
                self.obj_scale_x_spin: d.get("scale_x", 1.0),
                self.obj_scale_y_spin: d.get("scale_y", 1.0),
                self.obj_pivot_x_spin: d.get("pivot_x", 0.0),
                self.obj_pivot_y_spin: d.get("pivot_y", 0.0),
                self.obj_font_size_spin: d.get("font_size", 48.0),
            }
            for w, v in values.items():
                with QSignalBlocker(w):
                    w.setValue(float(v))
            with QSignalBlocker(self.obj_text_edit):
                self.obj_text_edit.setText(str(d.get("text", "")))
            is_text = d.get("type") == "text"
            self.obj_text_edit.setEnabled(is_text)
            self.obj_font_size_spin.setEnabled(is_text)
        self._updating = False


# ---------------------------------------------------------------------------
# Библиотека символов
# ---------------------------------------------------------------------------

class SymbolListWidget(QListWidget):
    def mimeData(self, items: List[QListWidgetItem]) -> Any:
        md = super().mimeData(items)
        if items:
            sid = str(items[0].data(Qt.ItemDataRole.UserRole) or "")
            md.setData(SYMBOL_MIME, QByteArray(sid.encode("utf-8")))
            md.setText(sid)
        return md


class LibraryPanel(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.window = window
        self._updating = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.list = SymbolListWidget()
        self.list.setViewMode(QListView.ViewMode.IconMode)
        self.list.setIconSize(QSize(76, 76))
        self.list.setGridSize(QSize(104, 108))
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setDragEnabled(True)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.list.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.list.setAcceptDrops(False)
        self.list.itemDoubleClicked.connect(self._place_selected)
        layout.addWidget(self.list, 1)

        row1 = QHBoxLayout()
        b_create = QPushButton("Из выделения")
        b_place = QPushButton("На сцену")
        b_import = QPushButton("Импорт PNG")
        row1.addWidget(b_create)
        row1.addWidget(b_place)
        row1.addWidget(b_import)
        layout.addLayout(row1)
        row2 = QHBoxLayout()
        b_rename = QPushButton("Переименовать")
        b_delete = QPushButton("Удалить")
        row2.addWidget(b_rename)
        row2.addWidget(b_delete)
        row2.addStretch(1)
        layout.addLayout(row2)
        self.hint = QLabel("Перетащите символ на холст или дважды щёлкните по нему.")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        b_create.clicked.connect(self.window.create_symbol_from_selection)
        b_place.clicked.connect(self._place_selected)
        b_import.clicked.connect(self.window.import_png_as_symbol)
        b_rename.clicked.connect(self._rename)
        b_delete.clicked.connect(self._delete)

    def selected_symbol_id(self) -> Optional[str]:
        item = self.list.currentItem()
        return str(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def refresh(self) -> None:
        self._updating = True
        self.list.clear()
        for sym in self.window.project.get("symbols", []):
            item = QListWidgetItem(sym["name"])
            item.setData(Qt.ItemDataRole.UserRole, sym["id"])
            item.setIcon(QIcon(render_symbol_to_pixmap(sym, self.window.symbol_map)))
            item.setToolTip(f"{sym['name']} · {sym['width']:.0f}×{sym['height']:.0f}")
            self.list.addItem(item)
        self._updating = False

    def _place_selected(self, _item: Any = None) -> None:
        sid = self.selected_symbol_id()
        if sid:
            self.window.place_symbol(sid)
        else:
            QMessageBox.information(self, APP_NAME, "Сначала выберите символ.")

    def _rename(self) -> None:
        sid = self.selected_symbol_id()
        if sid:
            self.window.rename_symbol(sid)

    def _delete(self) -> None:
        sid = self.selected_symbol_id()
        if sid:
            self.window.delete_symbol(sid)


# ---------------------------------------------------------------------------
# Панель слоёв
# ---------------------------------------------------------------------------

class LayersPanel(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.window = window
        self._updating = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._row_changed)
        layout.addWidget(self.list, 1)

        row1 = QHBoxLayout()
        b_add, b_dup, b_del = QPushButton("+"), QPushButton("⧉"), QPushButton("−")
        for b, tip in ((b_add, "Добавить слой"), (b_dup, "Дублировать слой"), (b_del, "Удалить слой")):
            b.setToolTip(tip)
            b.setMaximumWidth(42)
            row1.addWidget(b)
        row1.addStretch(1)
        layout.addLayout(row1)
        row2 = QHBoxLayout()
        b_up, b_down, b_rename, b_vis, b_lock = (
            QPushButton("↑"), QPushButton("↓"), QPushButton("Имя"),
            QPushButton("👁"), QPushButton("🔒")
        )
        for b, tip in ((b_up, "Выше"), (b_down, "Ниже"), (b_rename, "Переименовать"),
                       (b_vis, "Видимость"), (b_lock, "Блокировка")):
            b.setToolTip(tip)
            b.setMaximumWidth(54)
            row2.addWidget(b)
        row2.addStretch(1)
        layout.addLayout(row2)
        self.opacity_label = QLabel("Непрозрачность слоя: 100%")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(0, 100)
        layout.addWidget(self.opacity_label)
        layout.addWidget(self.opacity_slider)

        b_add.clicked.connect(self.window.add_layer)
        b_dup.clicked.connect(self.window.duplicate_layer)
        b_del.clicked.connect(self.window.delete_layer)
        b_up.clicked.connect(lambda: self.window.move_layer(-1))
        b_down.clicked.connect(lambda: self.window.move_layer(1))
        b_rename.clicked.connect(lambda: self.window.rename_layer())
        b_vis.clicked.connect(lambda: self.window.toggle_layer_visible())
        b_lock.clicked.connect(lambda: self.window.toggle_layer_locked())
        self.opacity_slider.valueChanged.connect(self._opacity_changed)
        self.opacity_slider.sliderReleased.connect(self.window.flush_continuous_edit)

    def _row_changed(self, row: int) -> None:
        if self._updating or row < 0:
            return
        item = self.list.item(row)
        if item:
            self.window.set_active_layer(str(item.data(Qt.ItemDataRole.UserRole)))

    def _opacity_changed(self, value: int) -> None:
        if self._updating:
            return
        self.window.set_layer_opacity(float(value) / 100.0, continuous=True)

    def refresh(self) -> None:
        p = self.window.project
        self._updating = True
        self.list.clear()
        current_row = 0
        for i, layer in enumerate(p["layers"]):
            vis = "●" if layer["visible"] else "○"
            lock = "🔒" if layer["locked"] else "🔓"
            item = QListWidgetItem(f"{vis}  {lock}  {layer['name']}  [{int(layer['opacity'] * 100)}%]")
            item.setData(Qt.ItemDataRole.UserRole, layer["id"])
            self.list.addItem(item)
            if layer["id"] == self.window.active_layer_id:
                current_row = i
        with QSignalBlocker(self.list):
            self.list.setCurrentRow(current_row)
        layer = self.window.active_layer()
        with QSignalBlocker(self.opacity_slider):
            self.opacity_slider.setValue(int(layer["opacity"] * 100))
        self.opacity_label.setText(f"Непрозрачность слоя: {int(layer['opacity'] * 100)}%")
        self._updating = False


# ---------------------------------------------------------------------------
# Таймлайн
# ---------------------------------------------------------------------------

class TimelineCornerWidget(QWidget):
    def __init__(self, timeline: "TimelineDock"):
        super().__init__()
        self.timeline = timeline
        self.setFixedSize(HEADER_W, RULER_H)

    def paintEvent(self, event: Any) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#1a202b"))
        p.setPen(QPen(QColor("#39455a"), 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.setPen(QColor("#a9bdd8"))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        p.drawText(self.rect().adjusted(9, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter, "СЛОИ / КАДРЫ")
        p.end()


class FrameRulerWidget(QWidget):
    def __init__(self, timeline: "TimelineDock"):
        super().__init__()
        self.timeline = timeline
        self.dragging = False
        self.setMouseTracking(True)

    def frame_at_x(self, x: float) -> int:
        return int(clamp(int(x // self.timeline.frame_width), 0, self.timeline.window.project["frame_count"] - 1))

    def paintEvent(self, event: Any) -> None:
        w = self.timeline.window
        fw = self.timeline.frame_width
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#171c25"))
        p.setPen(QPen(QColor("#2c3546"), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        onion = w.project["onion"]
        if onion["enabled"]:
            cur = w.current_frame
            if onion["prev"]:
                x0 = (cur - onion["prev"]) * fw
                p.fillRect(QRectF(x0, 0, onion["prev"] * fw, RULER_H), QColor(255, 95, 95, 35))
            if onion["next"]:
                x0 = (cur + 1) * fw
                p.fillRect(QRectF(x0, 0, onion["next"] * fw, RULER_H), QColor(77, 210, 255, 35))
        step = 1 if fw >= 14 else 2
        label_every = 5 if fw >= 14 else 10
        p.setFont(QFont("Segoe UI", 8))
        for f in range(0, w.project["frame_count"], step):
            x = f * fw
            major = f % label_every == 0
            p.setPen(QColor("#667791") if major else QColor("#39445a"))
            p.drawLine(QPointF(x, RULER_H - (11 if major else 6)), QPointF(x, RULER_H - 1))
            if major:
                p.setPen(QColor("#a9bdd8"))
                p.drawText(QRectF(x + 2, 2, fw * label_every, 14), Qt.AlignmentFlag.AlignLeft, str(f + 1))
        x = w.current_frame * fw + fw / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(QColor("#ff5c70")))
        poly = QPolygonF([
            QPointF(x - 6, 2), QPointF(x + 6, 2), QPointF(x, 13)
        ])
        p.drawPolygon(poly)
        p.end()

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            self.timeline.window.set_current_frame(self.frame_at_x(event.position().x()), rebuild=True)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if self.dragging:
            self.timeline.window.set_current_frame(self.frame_at_x(event.position().x()), rebuild=True)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        self.dragging = False
        super().mouseReleaseEvent(event)


class LayerHeaderWidget(QWidget):
    def __init__(self, timeline: "TimelineDock"):
        super().__init__()
        self.timeline = timeline
        self.setMouseTracking(True)

    def layer_at_y(self, y: float) -> Optional[Dict[str, Any]]:
        layers = self.timeline.window.project["layers"]
        idx = int(y // ROW_H)
        return layers[idx] if 0 <= idx < len(layers) else None

    def paintEvent(self, event: Any) -> None:
        w = self.timeline.window
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#151a23"))
        p.setFont(QFont("Segoe UI", 9))
        fm = p.fontMetrics()
        for i, layer in enumerate(w.project["layers"]):
            y = i * ROW_H
            active = layer["id"] == w.active_layer_id
            p.fillRect(QRectF(0, y, HEADER_W, ROW_H), QColor("#263c52") if active else QColor("#1a202b"))
            p.setPen(QPen(QColor("#2b3546"), 1))
            p.drawLine(0, y + ROW_H - 1, HEADER_W, y + ROW_H - 1)
            p.setPen(QColor("#eaf2ff" if active else "#b8c7dc"))
            p.drawText(QRectF(10, y + 6, 20, 20), Qt.AlignmentFlag.AlignCenter, "●" if layer["visible"] else "○")
            p.drawText(QRectF(32, y + 6, 20, 20), Qt.AlignmentFlag.AlignCenter, "🔒" if layer["locked"] else "🔓")
            p.setPen(QColor("#f2f6ff" if active else "#cbd7e8"))
            name = fm.elidedText(layer["name"], Qt.TextElideMode.ElideRight, 120)
            p.drawText(QRectF(60, y + 4, 120, 22), Qt.AlignmentFlag.AlignVCenter, name)
            p.setPen(QColor("#7f91aa"))
            p.drawText(QRectF(184, y + 4, 40, 22), Qt.AlignmentFlag.AlignVCenter, f"{int(layer['opacity'] * 100)}%")
        p.end()

    def mousePressEvent(self, event: Any) -> None:
        layer = self.layer_at_y(event.position().y())
        if not layer:
            return
        x = event.position().x()
        if event.button() == Qt.MouseButton.LeftButton:
            if x < 28:
                self.timeline.window.toggle_layer_visible(layer["id"])
            elif x < 56:
                self.timeline.window.toggle_layer_locked(layer["id"])
            else:
                self.timeline.window.set_active_layer(layer["id"])
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: Any) -> None:
        layer = self.layer_at_y(event.position().y())
        if layer and event.position().x() >= 56:
            self.timeline.window.set_active_layer(layer["id"])
            self.timeline.window.rename_layer(layer["id"])
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event: Any) -> None:
        layer = self.layer_at_y(event.position().y())
        if layer:
            self.timeline.window.show_timeline_context_menu(event.globalPos(), self.timeline.window.current_frame, layer["id"])
        event.accept()


class FrameGridWidget(QWidget):
    def __init__(self, timeline: "TimelineDock"):
        super().__init__()
        self.timeline = timeline
        self.dragging = False
        self.setMouseTracking(True)

    def frame_at_x(self, x: float) -> int:
        return int(clamp(int(x // self.timeline.frame_width), 0, self.timeline.window.project["frame_count"] - 1))

    def layer_at_y(self, y: float) -> Optional[Dict[str, Any]]:
        layers = self.timeline.window.project["layers"]
        idx = int(y // ROW_H)
        return layers[idx] if 0 <= idx < len(layers) else None

    def paintEvent(self, event: Any) -> None:
        w = self.timeline.window
        fw = self.timeline.frame_width
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#11161e"))
        layers = w.project["layers"]
        frame_count = w.project["frame_count"]
        for row, layer in enumerate(layers):
            y = row * ROW_H
            active = layer["id"] == w.active_layer_id
            if active:
                p.fillRect(QRectF(0, y, self.width(), ROW_H), QColor(38, 60, 82, 80))
            keys = layer_keys(layer)
            for pos, key in enumerate(keys):
                if key >= frame_count:
                    continue
                frame = layer["frames"][str(key)]
                next_idx = keys[pos + 1] if pos + 1 < len(keys) else frame_count
                end = min(next_idx, frame_count)
                span = QRectF(key * fw, y + 3, max(fw, (end - key) * fw), ROW_H - 6)
                tween = frame.get("tween", "none")
                if tween == "motion":
                    p.fillRect(span, QColor(45, 150, 190, 55))
                elif tween == "classic":
                    p.fillRect(span, QColor(150, 90, 190, 55))
                else:
                    p.fillRect(span, QColor(70, 82, 102, 38))
                if tween in ("motion", "classic") and end - key > 1:
                    color = QColor("#7ce0ff") if tween == "motion" else QColor("#d4a1ff")
                    pen = QPen(color, 1.5)
                    p.setPen(pen)
                    ax = (end - 1) * fw + fw * 0.45
                    ay = y + ROW_H / 2
                    p.drawLine(QPointF(key * fw + fw * 0.55, ay), QPointF(ax, ay))
                    p.drawLine(QPointF(ax, ay), QPointF(ax - 5, ay - 4))
                    p.drawLine(QPointF(ax, ay), QPointF(ax - 5, ay + 4))
            for f in range(frame_count):
                x = f * fw
                p.setPen(QColor(85, 100, 125, 80) if f % 5 == 0 else QColor(55, 66, 84, 55))
                p.drawLine(QPointF(x, y), QPointF(x, y + ROW_H))
            p.setPen(QPen(QColor("#2b3546"), 1))
            p.drawLine(0, y + ROW_H - 1, self.width(), y + ROW_H - 1)
            for key in keys:
                if key >= frame_count:
                    continue
                frame = layer["frames"][str(key)]
                cx = key * fw + fw / 2
                cy = y + ROW_H / 2
                if frame["kind"] == "blank":
                    p.setPen(QPen(QColor("#c8d5e8"), 1.4))
                    p.setBrush(QBrush(Qt.BrushStyle.NoBrush))
                    p.drawEllipse(QPointF(cx, cy), 4.5, 4.5)
                else:
                    p.setPen(QPen(QColor("#10151b"), 1))
                    p.setBrush(QBrush(QColor("#4cc2ff")))
                    poly = QPolygonF([
                        QPointF(cx, cy - 6), QPointF(cx + 6, cy),
                        QPointF(cx, cy + 6), QPointF(cx - 6, cy),
                    ])
                    p.drawPolygon(poly)
                if frame.get("label"):
                    p.setPen(QColor("#ffd479"))
                    p.drawText(QPointF(cx + 7, y + 12), "◆")
        x = w.current_frame * fw + fw / 2
        p.setPen(QPen(QColor("#ff5c70"), 1.6))
        p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        p.end()

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragging = True
            layer = self.layer_at_y(event.position().y())
            if layer:
                self.timeline.window.set_active_layer(layer["id"])
            self.timeline.window.set_current_frame(self.frame_at_x(event.position().x()), rebuild=True)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if self.dragging:
            self.timeline.window.set_current_frame(self.frame_at_x(event.position().x()), rebuild=True)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        self.dragging = False
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event: Any) -> None:
        layer = self.layer_at_y(event.position().y())
        if layer:
            self.timeline.window.show_timeline_context_menu(
                event.globalPos(), self.frame_at_x(event.position().x()), layer["id"]
            )
        event.accept()


class TimelineDock(QWidget):
    def __init__(self, window: "MainWindow"):
        super().__init__(window)
        self.window = window
        self.frame_width = DEFAULT_FW
        self._updating = False
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        toolbar = QWidget()
        tv = QVBoxLayout(toolbar)
        tv.setContentsMargins(6, 4, 6, 4)
        tv.setSpacing(4)
        row1 = QHBoxLayout()
        self.first_btn = self._action_button("first_frame", "⏮", "Первый кадр")
        self.prev_btn = self._action_button("prev_frame", "◀", "Предыдущий кадр")
        self.play_btn = self._action_button("play", "▶", "Воспроизведение / пауза")
        self.stop_btn = self._action_button("stop", "■", "Стоп")
        self.next_btn = self._action_button("next_frame", "▶", "Следующий кадр")
        self.last_btn = self._action_button("last_frame", "⏭", "Последний кадр")
        self.loop_btn = QToolButton()
        self.loop_btn.setText("Цикл")
        self.loop_btn.setCheckable(True)
        self.loop_btn.setAutoRaise(True)
        row1.addWidget(self.first_btn)
        row1.addWidget(self.prev_btn)
        row1.addWidget(self.play_btn)
        row1.addWidget(self.stop_btn)
        row1.addWidget(self.next_btn)
        row1.addWidget(self.last_btn)
        row1.addWidget(self.loop_btn)
        row1.addSpacing(8)
        self.frame_spin = QSpinBox()
        self.frame_spin.setPrefix("Кадр ")
        self.frame_spin.setFixedWidth(110)
        row1.addWidget(self.frame_spin)
        self.fps_spin = QDoubleSpinBox()
        self.fps_spin.setRange(1.0, 120.0)
        self.fps_spin.setDecimals(2)
        self.fps_spin.setSuffix(" FPS")
        self.fps_spin.setFixedWidth(105)
        self.fps_spin.setKeyboardTracking(False)
        row1.addWidget(self.fps_spin)
        self.frames_spin = QSpinBox()
        self.frames_spin.setRange(1, 6000)
        self.frames_spin.setSuffix(" кдр")
        self.frames_spin.setFixedWidth(105)
        self.frames_spin.setKeyboardTracking(False)
        row1.addWidget(self.frames_spin)
        row1.addSpacing(8)
        row1.addWidget(QLabel("Масштаб"))
        self.width_slider = QSlider(Qt.Orientation.Horizontal)
        self.width_slider.setRange(8, 48)
        self.width_slider.setValue(DEFAULT_FW)
        self.width_slider.setFixedWidth(90)
        row1.addWidget(self.width_slider)
        self.onion_btn = QToolButton()
        self.onion_btn.setText("Калька")
        self.onion_btn.setCheckable(True)
        self.onion_btn.setAutoRaise(True)
        row1.addWidget(self.onion_btn)
        self.onion_prev_spin = QSpinBox()
        self.onion_prev_spin.setRange(0, 5)
        self.onion_prev_spin.setPrefix("−")
        self.onion_prev_spin.setFixedWidth(52)
        self.onion_next_spin = QSpinBox()
        self.onion_next_spin.setRange(0, 5)
        self.onion_next_spin.setPrefix("+")
        self.onion_next_spin.setFixedWidth(52)
        self.onion_opacity_spin = QDoubleSpinBox()
        self.onion_opacity_spin.setRange(0.02, 0.9)
        self.onion_opacity_spin.setSingleStep(0.05)
        self.onion_opacity_spin.setDecimals(2)
        self.onion_opacity_spin.setFixedWidth(70)
        row1.addWidget(self.onion_prev_spin)
        row1.addWidget(self.onion_next_spin)
        row1.addWidget(self.onion_opacity_spin)
        row1.addStretch(1)
        tv.addLayout(row1)

        row2 = QHBoxLayout()
        self.f5_btn = self._action_button("insert_frame", "F5", "Вставить кадр со сдвигом")
        self.f6_btn = self._action_button("keyframe", "F6", "Ключевой кадр")
        self.f7_btn = self._action_button("blank_keyframe", "F7", "Пустой ключевой кадр")
        self.motion_btn = self._action_button("motion_tween", "Motion", "Motion Tween")
        self.classic_btn = self._action_button("classic_tween", "Classic", "Classic Tween")
        self.no_tween_btn = self._action_button("remove_tween", "Без tween", "Убрать интерполяцию")
        row2.addWidget(self.f5_btn)
        row2.addWidget(self.f6_btn)
        row2.addWidget(self.f7_btn)
        row2.addWidget(self._vsep())
        row2.addWidget(self.motion_btn)
        row2.addWidget(self.classic_btn)
        row2.addWidget(self.no_tween_btn)
        row2.addSpacing(8)
        row2.addWidget(QLabel("Ease"))
        self.ease_spin = QDoubleSpinBox()
        self.ease_spin.setRange(-1.0, 1.0)
        self.ease_spin.setSingleStep(0.1)
        self.ease_spin.setDecimals(2)
        self.ease_spin.setFixedWidth(72)
        self.ease_spin.setKeyboardTracking(False)
        row2.addWidget(self.ease_spin)
        row2.addWidget(self._vsep())
        self.add_layer_btn = self._action_button("add_layer", "+ Слой", "Добавить слой")
        self.del_layer_btn = self._action_button("delete_layer", "− Слой", "Удалить слой")
        self.layer_up_btn = self._action_button("layer_up", "↑", "Слой выше")
        self.layer_down_btn = self._action_button("layer_down", "↓", "Слой ниже")
        row2.addWidget(self.add_layer_btn)
        row2.addWidget(self.del_layer_btn)
        row2.addWidget(self.layer_up_btn)
        row2.addWidget(self.layer_down_btn)
        row2.addStretch(1)
        tv.addLayout(row2)
        root.addWidget(toolbar)

        content = QWidget()
        grid = QGridLayout(content)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        self.corner = TimelineCornerWidget(self)
        self.ruler = FrameRulerWidget(self)
        self.header = LayerHeaderWidget(self)
        self.cells = FrameGridWidget(self)

        self.ruler_scroll = self._scroll_area(self.ruler, False, False)
        self.ruler_scroll.setFixedHeight(RULER_H)
        self.header_scroll = self._scroll_area(self.header, False, False)
        self.header_scroll.setFixedWidth(HEADER_W)
        self.cells_scroll = self._scroll_area(self.cells, True, True)
        self.header_spacer = QWidget()
        self.header_spacer.setFixedHeight(16)
        grid.addWidget(self.corner, 0, 0)
        grid.addWidget(self.ruler_scroll, 0, 1)
        grid.addWidget(self.header_scroll, 1, 0)
        grid.addWidget(self.cells_scroll, 1, 1)
        grid.addWidget(self.header_spacer, 2, 0)
        grid.setRowStretch(1, 1)
        grid.setColumnStretch(1, 1)
        root.addWidget(content, 1)

        self.cells_scroll.horizontalScrollBar().valueChanged.connect(
            self.ruler_scroll.horizontalScrollBar().setValue
        )
        self.cells_scroll.verticalScrollBar().valueChanged.connect(
            self.header_scroll.verticalScrollBar().setValue
        )

        self.frame_spin.valueChanged.connect(lambda v: self.window.set_current_frame(int(v), rebuild=True))
        self.fps_spin.valueChanged.connect(lambda v: self.window.set_fps(float(v), continuous=True))
        self.frames_spin.valueChanged.connect(lambda v: self.window.set_frame_count(int(v), continuous=True))
        self.fps_spin.editingFinished.connect(self.window.flush_continuous_edit)
        self.frames_spin.editingFinished.connect(self.window.flush_continuous_edit)
        self.width_slider.valueChanged.connect(self.set_frame_width)
        self.onion_btn.toggled.connect(self.window.set_onion_enabled)
        self.onion_prev_spin.valueChanged.connect(self._onion_changed)
        self.onion_next_spin.valueChanged.connect(self._onion_changed)
        self.onion_opacity_spin.valueChanged.connect(self._onion_changed)
        self.loop_btn.toggled.connect(self.window.set_loop)
        self.ease_spin.valueChanged.connect(lambda v: self.window.set_ease(float(v), continuous=True))
        self.ease_spin.editingFinished.connect(self.window.flush_continuous_edit)

    def _vsep(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.VLine)
        line.setFrameShadow(QFrame.Shadow.Sunken)
        line.setStyleSheet("color: #39455a;")
        return line

    def _action_button(self, action_name: str, text: str, tooltip: str) -> QToolButton:
        btn = QToolButton()
        action = self.window.actions[action_name]
        btn.setDefaultAction(action)
        btn.setText(text)
        btn.setToolTip(tooltip)
        btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        btn.setAutoRaise(True)
        return btn

    def _scroll_area(self, widget: QWidget, h: bool, v: bool) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidget(widget)
        sa.setWidgetResizable(False)
        sa.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        sa.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded if h else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        sa.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded if v else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        return sa

    def _onion_changed(self, _value: Any = None) -> None:
        if self._updating:
            return
        self.window.set_onion_settings(
            int(self.onion_prev_spin.value()),
            int(self.onion_next_spin.value()),
            float(self.onion_opacity_spin.value()),
        )

    def set_frame_width(self, value: int) -> None:
        self.frame_width = int(clamp(int(value), 8, 48))
        self.window.project["ui"]["frame_width"] = self.frame_width
        self.refresh_sizes()
        self.ensure_frame_visible(self.window.current_frame)

    def refresh_sizes(self) -> None:
        frames = self.window.project["frame_count"]
        rows = len(self.window.project["layers"])
        w = max(1, frames * self.frame_width)
        h = max(ROW_H, rows * ROW_H)
        self.ruler.setFixedSize(w, RULER_H)
        self.header.setFixedSize(HEADER_W, h)
        self.cells.setFixedSize(w, h)
        self.header_spacer.setFixedHeight(max(8, self.cells_scroll.horizontalScrollBar().height()))
        self.ruler_scroll.horizontalScrollBar().setRange(0, max(0, w - self.ruler_scroll.viewport().width()))
        self.cells_scroll.updateGeometry()
        self.ruler.update()
        self.header.update()
        self.cells.update()
        self.corner.update()

    def ensure_frame_visible(self, frame: int) -> None:
        x = frame * self.frame_width + self.frame_width / 2
        bar = self.cells_scroll.horizontalScrollBar()
        vp = self.cells_scroll.viewport().width()
        if x < bar.value() + self.frame_width or x > bar.value() + vp - self.frame_width:
            bar.setValue(int(clamp(x - vp / 2, 0, max(0, bar.maximum()))))

    def update_markers(self) -> None:
        self.ruler.update()
        self.cells.update()
        self.header.update()

    def refresh_controls(self) -> None:
        p = self.window.project
        self._updating = True
        with QSignalBlocker(self.frame_spin):
            self.frame_spin.setRange(0, max(0, p["frame_count"] - 1))
            self.frame_spin.setValue(self.window.current_frame)
        with QSignalBlocker(self.fps_spin):
            self.fps_spin.setValue(float(p["fps"]))
        with QSignalBlocker(self.frames_spin):
            self.frames_spin.setValue(int(p["frame_count"]))
        with QSignalBlocker(self.width_slider):
            self.width_slider.setValue(self.frame_width)
        onion = p["onion"]
        with QSignalBlocker(self.onion_btn):
            self.onion_btn.setChecked(bool(onion["enabled"]))
        for w, v in ((self.onion_prev_spin, onion["prev"]),
                     (self.onion_next_spin, onion["next"]),
                     (self.onion_opacity_spin, onion["opacity"])):
            with QSignalBlocker(w):
                w.setValue(float(v) if isinstance(w, QDoubleSpinBox) else int(v))
        with QSignalBlocker(self.loop_btn):
            self.loop_btn.setChecked(self.window.loop_playback)
        _, frame = previous_keyframe(self.window.active_layer(), self.window.current_frame)
        with QSignalBlocker(self.ease_spin):
            self.ease_spin.setValue(float(frame.get("ease", 0.0)) if frame else 0.0)
        self.play_btn.setDefaultAction(self.window.actions["play"])
        self.play_btn.setText("▶" if not self.window.playing else "❚❚")
        self._updating = False

    def update_all(self) -> None:
        self.refresh_sizes()
        self.refresh_controls()
        self.update_markers()


# ---------------------------------------------------------------------------
# История
# ---------------------------------------------------------------------------

class History:
    """Стек состояний ДО изменения; текущее состояние хранится отдельно в MainWindow."""

    def __init__(self) -> None:
        self.stack: List[Dict[str, Any]] = []
        self.redo_stack: List[Dict[str, Any]] = []

    def reset(self, snapshot: Dict[str, Any]) -> None:
        self.stack = [copy.deepcopy(snapshot)]
        self.redo_stack = []

    def push(self, snapshot: Dict[str, Any]) -> None:
        self.stack.append(copy.deepcopy(snapshot))
        if len(self.stack) > 140:
            self.stack.pop(0)
        self.redo_stack.clear()

    def discard_last(self) -> None:
        if len(self.stack) > 1:
            self.stack.pop()

    def can_undo(self) -> bool:
        return len(self.stack) > 1

    def can_redo(self) -> bool:
        return bool(self.redo_stack)

    def undo(self, current: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self.can_undo():
            return None
        self.redo_stack.append(copy.deepcopy(current))
        return copy.deepcopy(self.stack.pop())

    def redo(self, current: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not self.can_redo():
            return None
        self.stack.append(copy.deepcopy(current))
        return copy.deepcopy(self.redo_stack.pop())


# ---------------------------------------------------------------------------
# Гайд по использованию (встроенный)
# ---------------------------------------------------------------------------

GUIDE_HTML = """
<h1 style="color:#4cc2ff">Animate Studio — гайд по использованию</h1>
<p>Ниже — всё, что нужно знать, чтобы начать рисовать и анимировать.</p>

<h2 style="color:#4cc2ff">1. Быстрый старт</h2>
<ol>
<li>Приложение открывается с белым холстом 1280x720. Размер меняется в панели
<b>Свойства</b> (справа, вкладка <b>Документ</b>) — ширина, высота, фон, FPS.</li>
<li>Выберите инструмент на верхней панели <b>Инструменты</b> или клавишей-буквой
(см. раздел 8).</li>
<li>Нарисуйте объект, затем переключитесь на <b>Выделение (V)</b> и кликните по нему —
справа появятся свойства объекта.</li>
<li><b>Ctrl+S</b> — сохранить проект (JSON), <b>Ctrl+O</b> — открыть, <b>Ctrl+E</b> — экспорт.</li>
</ol>

<h2 style="color:#4cc2ff">2. Как рисовать</h2>
<ul>
<li><b>Кисть (B)</b> — растровый мазок. Зажмите левую кнопку мыши и ведите по холсту.
Цвет, толщина и прозрачность берутся из панели <b>Свойства &rarr; Инструмент</b>.
Толщину можно менять и колесом мыши при выбранной кисти.</li>
<li><b>Перо (P)</b> — кривые Безье. Клик ставит опорную точку; <b>перетаскивание</b>
клавишей мыши при постановке точки вытягивает направляющие кривой.
<b>Клик по первой точке</b> замыкает контур; <b>Enter</b> завершает незамкнутый контур;
<b>Esc</b> — отмена. Созданную кривую можно выделить и трансформировать.</li>
<li><b>Прямоугольник (R) / Эллипс (E) / Линия (L) / Полигон (G)</b> — зажмите кнопку мыши
и протяните. <b>Shift</b> — правильный квадрат/круг или угол 45&deg; у линии.
Полигон: кликайте по точкам, <b>Enter</b> — завершить, <b>Esc</b> — отменить.</li>
<li><b>Заливка (K)</b> — заливает замкнутую область векторного или растрового объекта
цветом из свойств. Клик по объекту.</li>
<li><b>Ластик (X)</b> — стирает часть объекта: ведите по области, которую нужно удалить.
У растровых объектов вырезаются пиксели, у векторных — вычитается область из пути.</li>
<li><b>Текст (T)</b> — кликните по холсту и введите текст в появившемся диалоге.
Шрифт и размер — в панели свойств.</li>
<li><b>Alt</b> — временно отключить привязку к сетке; <b>Ctrl+колесо</b> — масштаб;
<b>средняя кнопка мыши</b> — панорамирование.</li>
</ul>

<h2 style="color:#4cc2ff">3. Как выбирать цвета</h2>
<ol>
<li>Справа откройте панель <b>Свойства</b>.</li>
<li>На вкладке <b>Инструмент</b> (настройки для новых объектов) или <b>Объект</b>
(для выбранного объекта) нажмите на цветной прямоугольник рядом со словом
<b>Заливка</b> или <b>Обводка</b>.</li>
<li>Откроется стандартный диалог цвета: выберите цвет на палитре или введите
hex-код (например <code>#FF5533</code>). Галочка «прозрачность» (альфа-канал)
доступна в том же диалоге.</li>
<li>Смените цвет и начните рисовать — новый инструмент использует его сразу;
если объект уже выбран — он перекрасится мгновенно.</li>
<li>Прозрачность всего объекта задаётся ползунком <b>Непрозрачность</b> (0–100%).</li>
<li>Толщина обводки — поле <b>Обводка</b> (в пикселях). Поставьте 0, чтобы убрать контур.</li>
</ol>

<h2 style="color:#4cc2ff">4. Выделение и трансформация</h2>
<ul>
<li><b>Выделение (V)</b>: клик — выбрать объект; <b>Shift+клик</b> — добавить к выделению;
<b>протяжка по пустому месту</b> — рамка выделения (lasso); <b>Ctrl+A</b> — выбрать всё.</li>
<li><b>Перемещение</b>: тяните выделенный объект мышью; стрелки клавиатуры — сдвиг на 1 px
(<b>Shift+стрелки</b> — на 10 px).</li>
<li><b>Трансформация (Q)</b>: по углам рамки — квадратные маркеры масштаба
(<b>Shift</b> — равномерно); маркер над рамкой — поворот (<b>Shift</b> — шаг 15&deg;);
<b>круглый маркер</b> с крестом — опорная точка (pivot), вокруг которой идут поворот и масштаб.</li>
<li>Точные значения X, Y, поворота, масштаба и pivot — поля в панели
<b>Свойства &rarr; Объект</b>.</li>
<li><b>Ctrl+D</b> — дублировать, <b>Delete</b> — удалить, <b>Ctrl+Z / Ctrl+Y</b> — отмена/повтор.</li>
</ul>

<h2 style="color:#4cc2ff">5. Слои</h2>
<ul>
<li>Панель <b>Слои</b> (справа, вкладка): верхний слой рисуется поверх нижних.</li>
<li>Кнопки: <b>+</b> — новый слой, <b>-</b> — удалить, дубликат, стрелки вверх/вниз — порядок.</li>
<li>Глаз — видимость слоя, замок — блокировка (случайно не сотрёте), ползунок снизу — непрозрачность слоя.</li>
<li>Активный слой подсвечен: рисование идёт только в него.</li>
</ul>

<h2 style="color:#4cc2ff">6. Таймлайн и анимация</h2>
<ul>
<li>Внизу — <b>таймлайн</b>: строки — слои, столбцы — кадры. Красный маркер — текущий кадр.</li>
<li><b>F5</b> — вставить кадр (удлинить предыдущее изображение), <b>F6</b> — ключевой кадр
(копия содержимого, которую можно менять), <b>F7</b> — пустой ключевой кадр.</li>
<li><b>Калька (Onion skin)</b> — кнопка луковицы в таймлайне (или в меню): пунктирные
полупрозрачные контуры предыдущих и следующих кадров помогают рисовать движение.
Количество кадров и прозрачность — в свойствах кадра/документа.</li>
<li><b>Motion Tween (F8)</b>: поставьте ключевой кадр (F6) на нужном кадре, измените
позицию/поворот/масштаб объектов на нём — программа интерполирует движение
от предыдущего ключа автоматически.</li>
<li><b>Classic Tween (F9)</b>: интерполяция цвета/формы между ключами; <b>F10</b> — убрать tween.</li>
<li>Ползунок <b>Easing</b> (-1...1) задаёт ускорение/замедление движения.</li>
<li><b>Пробел</b> — воспроизведение/пауза, <b>,</b> и <b>.</b> — предыдущий/следующий кадр.</li>
<li><b>ПКМ по кадру</b> — контекстное меню (вставить, удалить, сдвинуть кадры, задать tween).</li>
<li><b>FPS</b> (кадров в секунду) — поле в панели свойств Документ/Кадр.</li>
</ul>

<h2 style="color:#4cc2ff">7. Библиотека символов</h2>
<ul>
<li>Выделите один или несколько объектов и нажмите <b>Создать символ</b> (панель
<b>Библиотека</b>, вкладка справа) — объект сохранится для повторного использования.</li>
<li>Перетащите символ из библиотеки на холст (drag-and-drop) или кликните дважды —
появится новый экземпляр. Изменение символа обновит все его копии.</li>
<li>В библиотеку также импортируются PNG (кнопка «Импорт»).</li>
<li><b>Ctrl+G</b> — быстрое создание символа из выделения.</li>
</ul>

<h2 style="color:#4cc2ff">8. Экспорт и проекты</h2>
<ul>
<li><b>Ctrl+E</b> или меню <b>Файл &rarr; Экспорт</b>:
<ul>
<li><b>MP4</b> — видео для YouTube/соцсетей;</li>
<li><b>GIF</b> — анимированная картинка (поддержка прозрачности);</li>
<li><b>PNG-секвенция</b> — каждый кадр отдельным файлом (для монтажа в Premiere/After Effects).</li>
</ul></li>
<li><b>Ctrl+S / Ctrl+O</b> — сохранение и открытие проекта в JSON (вся сцена, слои, кадры, tween).
Файл проекта можно передавать между компьютерами.</li>
</ul>

<h2 style="color:#4cc2ff">9. Горячие клавиши</h2>
<table border="1" cellspacing="0" cellpadding="5" style="border-color:#39455a; border-collapse:collapse">
<tr style="background:#1b2330"><th>Клавиша</th><th>Действие</th></tr>
<tr><td>V / Q</td><td>Выделение / трансформация</td></tr>
<tr><td>B / P / X</td><td>Кисть / перо / ластик</td></tr>
<tr><td>R / E / L / G</td><td>Прямоугольник / эллипс / линия / полигон</td></tr>
<tr><td>K / T</td><td>Заливка / текст</td></tr>
<tr><td>F5 / F6 / F7</td><td>Кадр / ключевой кадр / пустой ключ</td></tr>
<tr><td>F8 / F9 / F10</td><td>Motion tween / Classic tween / убрать tween</td></tr>
<tr><td>Enter / Esc</td><td>Завершить / отменить перо и полигон</td></tr>
<tr><td>Пробел , .</td><td>Пуск/пауза, шаг кадров</td></tr>
<tr><td>Ctrl+Z / Ctrl+Y</td><td>Отмена / повтор</td></tr>
<tr><td>Ctrl+D / Delete</td><td>Дублировать / удалить</td></tr>
<tr><td>Ctrl+A / Ctrl+G</td><td>Выбрать всё / создать символ</td></tr>
<tr><td>Ctrl+S / O / E</td><td>Сохранить / открыть / экспорт</td></tr>
<tr><td>Ctrl+колесо / средняя кнопка</td><td>Масштаб / панорама</td></tr>
<tr><td>F1</td><td>Этот гайд</td></tr>
</table>
<p style="color:#8fa3bd">Совет: начните с простого — нарисуйте кружок на кадре 1, поставьте
F6 на кадре 12, сдвиньте объект, нажмите F8 (Motion Tween) и пробел — готовая анимация движения.</p>
"""


# ---------------------------------------------------------------------------
# Главное окно
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.project = create_default_project()
        self.tool_style = self.project["tool_style"]
        self.current_frame = 0
        self.active_layer_id = self.project["ui"]["active_layer_id"]
        self.current_tool = "select"
        self.current_path: Optional[str] = None
        self.dirty = False
        self.playing = False
        self.loop_playback = False
        self.last_dir = os.path.expanduser("~")
        self.symbol_map: Dict[str, Dict[str, Any]] = {}
        self.object_items: List[ObjectItem] = []
        self.actions: Dict[str, QAction] = {}
        self.tool_actions: Dict[str, QAction] = {}
        self.history = History()
        self._continuous_snapshot: Optional[Dict[str, Any]] = None
        self._continuous_timer = QTimer(self)
        self._continuous_timer.setSingleShot(True)
        self._continuous_timer.setInterval(550)
        self._continuous_timer.timeout.connect(self.flush_continuous_edit)
        self.play_timer = QTimer(self)
        self.play_timer.timeout.connect(self.playback_tick)
        self.settings = QSettings("ArenaAI", "AnimateStudio")

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setDockNestingEnabled(True)
        self.scene = CanvasScene(self)
        self.view = CanvasView(self.scene, self)
        self.setCentralWidget(self.view)
        self._create_status_bar()

        self.create_actions()
        self.create_menus()
        self.create_toolbars()
        self.create_docks()

        self.history.reset(copy.deepcopy(self.project))
        self.restore_settings()
        self.rebuild_all()
        self.set_tool("select")
        QTimer.singleShot(60, self.view.fit_to_window)
        if MISSING_OPTIONAL:
            self.show_status("Не найдены дополнительные модули: " + ", ".join(MISSING_OPTIONAL), 10000)

    # ---- UI -------------------------------------------------------------

    def _create_status_bar(self) -> None:
        bar = QStatusBar(self)
        self.setStatusBar(bar)
        self.status_tool = QLabel("Инструмент: Выделение")
        self.status_frame = QLabel("Кадр 1/120 · 24 FPS")
        self.status_coords = QLabel("X: 0  Y: 0")
        self.status_selection = QLabel("Выделено: 0")
        self.status_zoom = QLabel("100%")
        for w in (self.status_tool, self.status_frame, self.status_coords, self.status_selection, self.status_zoom):
            w.setStyleSheet("padding: 0 8px; color: #9fb2cc;")
            bar.addPermanentWidget(w)

    def create_actions(self) -> None:
        def act(key: str, text: str, icon: str, shortcut: Optional[str],
                callback: Any, checkable: bool = False) -> QAction:
            a = QAction(make_icon(icon), text, self)
            if shortcut:
                a.setShortcut(shortcut)
                a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            a.setCheckable(checkable)
            a.triggered.connect(callback)
            self.actions[key] = a
            return a

        act("new", "Новый проект", "□", "Ctrl+N", self.new_project)
        act("open", "Открыть проект…", "◆", "Ctrl+O", self.open_project)
        act("save", "Сохранить", "S", "Ctrl+S", self.save_project)
        act("save_as", "Сохранить как…", "S+", "Ctrl+Shift+S", self.save_project_as)
        act("export_mp4", "Экспорт в MP4…", "M", "", lambda: self.export_mp4())
        act("export_gif", "Экспорт в анимированный GIF…", "G", "", lambda: self.export_gif())
        act("export_png", "Экспорт в PNG-секвенцию…", "P", "", lambda: self.export_png_sequence())
        act("quit", "Выход", "×", "Ctrl+Q", self.close)

        act("undo", "Отменить", "↶", "Ctrl+Z", self.undo)
        act("redo", "Повторить", "↷", "Ctrl+Y", self.redo)
        act("delete", "Удалить выделенное", "⌫", "Delete", self.delete_selected_objects)
        act("duplicate", "Дублировать", "⧉", "Ctrl+D", self.duplicate_selected_objects)
        act("select_all", "Выделить всё", "▣", "Ctrl+A", self.select_all)
        act("deselect", "Снять выделение", "○", "Esc", self.deselect_all)
        act("bring_front", "На передний план", "⇈", "", self.bring_to_front)
        act("send_back", "На задний план", "⇊", "", self.send_to_back)
        act("bring_forward", "На один вперёд", "↑", "", self.bring_forward)
        act("send_backward", "На один назад", "↓", "", self.send_backward)

        act("first_frame", "Первый кадр", "⏮", "Home", lambda: self.set_current_frame(0, rebuild=True, center=True))
        act("prev_frame", "Предыдущий кадр", "◀", ",", lambda: self.set_current_frame(self.current_frame - 1, rebuild=True, center=True))
        act("next_frame", "Следующий кадр", "▶", ".", lambda: self.set_current_frame(self.current_frame + 1, rebuild=True, center=True))
        act("last_frame", "Последний кадр", "⏭", "End", lambda: self.set_current_frame(self.project["frame_count"] - 1, rebuild=True, center=True))
        act("play", "Воспроизведение / пауза", "▶", "Space", self.toggle_playback, True)
        act("stop", "Стоп", "■", "", self.stop_playback)
        act("loop", "Цикл", "∞", "", self.set_loop, True)
        act("insert_frame", "Вставить кадр (F5)", "F5", "F5", self.insert_hold_frame)
        act("keyframe", "Ключевой кадр (F6)", "F6", "F6", lambda: self.insert_keyframe("key"))
        act("blank_keyframe", "Пустой ключевой кадр (F7)", "F7", "F7", lambda: self.insert_keyframe("blank"))
        act("motion_tween", "Motion Tween", "M~", "F8", lambda: self.set_tween("motion"))
        act("classic_tween", "Classic Tween", "C~", "F9", lambda: self.set_tween("classic"))
        act("remove_tween", "Убрать tween", "×~", "F10", lambda: self.set_tween("none"))
        act("remove_keyframe", "Очистить ключевой кадр", "◇", "", self.delete_keyframe)
        act("remove_frame_shift", "Удалить кадр со сдвигом", "−", "", self.remove_frame_shift)
        act("duplicate_keyframe", "Дублировать ключевой кадр", "⧉", "", self.duplicate_keyframe)

        act("add_layer", "Добавить слой", "+", "Ctrl+Shift+N", self.add_layer)
        act("delete_layer", "Удалить слой", "−", "", self.delete_layer)
        act("duplicate_layer", "Дублировать слой", "⧉", "", self.duplicate_layer)
        act("layer_up", "Слой выше", "↑", "", lambda: self.move_layer(-1))
        act("layer_down", "Слой ниже", "↓", "", lambda: self.move_layer(1))
        act("rename_layer", "Переименовать слой", "T", "", lambda: self.rename_layer())
        act("toggle_visible", "Видимость слоя", "●", "", lambda: self.toggle_layer_visible())
        act("toggle_locked", "Блокировка слоя", "🔒", "", lambda: self.toggle_layer_locked())

        act("fit_view", "Вписать холст", "⤢", "Ctrl+0", self.view.fit_to_window)
        act("zoom_in", "Увеличить", "+", "Ctrl++", lambda: self.view.set_zoom(int(self.view.zoom * 1.2)))
        act("zoom_out", "Уменьшить", "−", "Ctrl+-", lambda: self.view.set_zoom(int(self.view.zoom / 1.2)))
        act("grid_toggle", "Сетка", "▦", "Ctrl+'", lambda: self.set_grid_enabled(not self.project["grid"]["enabled"]), True)
        act("onion_toggle", "Калька", "◍", "Ctrl+Shift+O", lambda: self.set_onion_enabled(not self.project["onion"]["enabled"]), True)
        act("about", "О программе", "i", "", self.about_dialog)
        act("guide", "Гайд по использованию", "G", "F1", self.guide_dialog)
        act("shortcuts", "Горячие клавиши", "?", "", self.shortcuts_dialog)

        group = QActionGroup(self)
        group.setExclusive(True)
        for tid, glyph, label, key in TOOL_INFO:
            a = QAction(make_icon(glyph), f"{label} ({key})", self)
            a.setCheckable(True)
            a.setShortcut(key)
            a.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            a.triggered.connect(lambda checked=False, t=tid: self.set_tool(t))
            group.addAction(a)
            self.tool_actions[tid] = a
            self.actions[f"tool_{tid}"] = a

    def create_menus(self) -> None:
        mb = self.menuBar()
        file_menu = mb.addMenu("Файл")
        for k in ("new", "open", "save", "save_as"):
            file_menu.addAction(self.actions[k])
        file_menu.addSeparator()
        exp = file_menu.addMenu("Экспорт")
        for k in ("export_mp4", "export_gif", "export_png"):
            exp.addAction(self.actions[k])
        file_menu.addSeparator()
        file_menu.addAction(self.actions["quit"])

        edit = mb.addMenu("Правка")
        for k in ("undo", "redo", "delete", "duplicate", "select_all", "deselect"):
            edit.addAction(self.actions[k])
        edit.addSeparator()
        arrange = edit.addMenu("Порядок")
        for k in ("bring_front", "send_back", "bring_forward", "send_backward"):
            arrange.addAction(self.actions[k])

        view = mb.addMenu("Вид")
        for k in ("fit_view", "zoom_in", "zoom_out", "grid_toggle", "onion_toggle"):
            view.addAction(self.actions[k])

        insert = mb.addMenu("Вставка")
        for tid, _, _, _ in TOOL_INFO:
            insert.addAction(self.tool_actions[tid])
        insert.addSeparator()
        for k in ("add_layer", "duplicate_layer", "rename_layer"):
            insert.addAction(self.actions[k])

        timeline = mb.addMenu("Таймлайн")
        for k in ("play", "loop", "prev_frame", "next_frame", "insert_frame", "keyframe",
                  "blank_keyframe", "motion_tween", "classic_tween", "remove_tween",
                  "remove_keyframe", "remove_frame_shift", "duplicate_keyframe"):
            timeline.addAction(self.actions[k])

        layer_menu = mb.addMenu("Слои")
        for k in ("add_layer", "delete_layer", "duplicate_layer", "layer_up", "layer_down",
                  "rename_layer", "toggle_visible", "toggle_locked"):
            layer_menu.addAction(self.actions[k])

        help_menu = mb.addMenu("Справка")
        help_menu.addAction(self.actions["guide"])
        help_menu.addAction(self.actions["shortcuts"])
        help_menu.addAction(self.actions["about"])

    def create_toolbars(self) -> None:
        file_tb = QToolBar("Файл", self)
        file_tb.setIconSize(QSize(24, 24))
        for k in ("new", "open", "save", "save_as"):
            file_tb.addAction(self.actions[k])
        file_tb.addSeparator()
        file_tb.addAction(self.actions["export_mp4"])
        file_tb.addAction(self.actions["export_gif"])
        file_tb.addAction(self.actions["export_png"])
        self.addToolBar(file_tb)

        edit_tb = QToolBar("Правка", self)
        edit_tb.setIconSize(QSize(24, 24))
        for k in ("undo", "redo", "delete", "duplicate", "bring_front", "send_back"):
            edit_tb.addAction(self.actions[k])
        self.addToolBar(edit_tb)

        view_tb = QToolBar("Вид", self)
        view_tb.setIconSize(QSize(24, 24))
        view_tb.addAction(self.actions["zoom_out"])
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(10, 400)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(120)
        self.zoom_slider.valueChanged.connect(self.view.set_zoom)
        view_tb.addWidget(QLabel("Масштаб"))
        view_tb.addWidget(self.zoom_slider)
        view_tb.addAction(self.actions["zoom_in"])
        view_tb.addAction(self.actions["fit_view"])
        view_tb.addSeparator()
        view_tb.addAction(self.actions["grid_toggle"])
        view_tb.addAction(self.actions["onion_toggle"])
        self.addToolBar(view_tb)

        tools_tb = QToolBar("Инструменты", self)
        tools_tb.setOrientation(Qt.Orientation.Vertical)
        tools_tb.setIconSize(QSize(30, 30))
        tools_tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        for tid, _, _, _ in TOOL_INFO:
            tools_tb.addAction(self.tool_actions[tid])
        self.addToolBar(Qt.ToolBarArea.LeftToolBarArea, tools_tb)

    def create_docks(self) -> None:
        right = QDockWidget("Свойства · Библиотека · Слои", self)
        right.setObjectName("RightDock")
        right.setAllowedAreas(Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea)
        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        self.properties_panel = PropertiesPanel(self)
        self.library_panel = LibraryPanel(self)
        self.layers_panel = LayersPanel(self)
        tabs.addTab(self.properties_panel, "Свойства")
        tabs.addTab(self.library_panel, "Библиотека")
        tabs.addTab(self.layers_panel, "Слои")
        right.setWidget(tabs)
        self.right_dock = right
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, right)

        bottom = QDockWidget("Таймлайн / монтажный стол", self)
        bottom.setObjectName("TimelineDock")
        bottom.setAllowedAreas(Qt.DockWidgetArea.BottomDockWidgetArea | Qt.DockWidgetArea.TopDockWidgetArea)
        bottom.setMinimumHeight(220)
        self.timeline_dock = TimelineDock(self)
        bottom.setWidget(self.timeline_dock)
        self.bottom_dock = bottom
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, bottom)
        self.resizeDocks([bottom], [270], Qt.Orientation.Vertical)
        self.resizeDocks([right], [350], Qt.Orientation.Horizontal)

    # ---- настройки окна -------------------------------------------------

    def restore_settings(self) -> None:
        geom = self.settings.value("geometry")
        state = self.settings.value("windowState")
        if geom:
            self.restoreGeometry(geom)
        else:
            self.resize(1600, 950)
        if state:
            self.restoreState(state)
        self.last_dir = str(self.settings.value("lastDir", self.last_dir))

    def save_settings(self) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState", self.saveState())
        self.settings.setValue("lastDir", self.last_dir)

    def closeEvent(self, event: Any) -> None:
        self.flush_continuous_edit()
        if self.dirty and not self.confirm_discard():
            event.ignore()
            return
        self.stop_playback()
        self.save_settings()
        super().closeEvent(event)

    def confirm_discard(self) -> bool:
        res = QMessageBox.question(
            self, APP_NAME, "Сохранить изменения в текущем проекте?",
            QMessageBox.StandardButton.Save |
            QMessageBox.StandardButton.Discard |
            QMessageBox.StandardButton.Cancel,
        )
        if res == QMessageBox.StandardButton.Save:
            return self.save_project()
        if res == QMessageBox.StandardButton.Discard:
            return True
        return False

    # ---- история --------------------------------------------------------

    def push_history(self) -> None:
        self.flush_continuous_edit()
        self.history.push(copy.deepcopy(self.project))
        self.update_actions()

    def begin_continuous_edit(self) -> None:
        if self._continuous_snapshot is None:
            self._continuous_snapshot = copy.deepcopy(self.project)
        self._continuous_timer.start()

    def flush_continuous_edit(self) -> None:
        if self._continuous_snapshot is not None:
            self.history.push(self._continuous_snapshot)
            self._continuous_snapshot = None
            self._continuous_timer.stop()
            self.update_actions()

    def undo(self) -> None:
        self.flush_continuous_edit()
        snap = self.history.undo(copy.deepcopy(self.project))
        if snap is not None:
            self.restore_snapshot(snap)
            self.show_status("Отменено", 1200)

    def redo(self) -> None:
        self.flush_continuous_edit()
        snap = self.history.redo(copy.deepcopy(self.project))
        if snap is not None:
            self.restore_snapshot(snap)
            self.show_status("Повторено", 1200)

    def restore_snapshot(self, snap: Dict[str, Any]) -> None:
        self.project = normalize_project(snap)
        self.tool_style = self.project["tool_style"]
        self.active_layer_id = self.project["ui"]["active_layer_id"]
        self.current_frame = int(clamp(self.current_frame, 0, self.project["frame_count"] - 1))
        self.refresh_symbol_map()
        self.rebuild_all()
        self.mark_dirty()

    # ---- общие состояния -------------------------------------------------

    def mark_dirty(self) -> None:
        self.dirty = True
        self.update_title()

    def set_dirty(self, value: bool) -> None:
        self.dirty = bool(value)
        self.update_title()

    def update_title(self) -> None:
        name = os.path.basename(self.current_path) if self.current_path else self.project["name"]
        self.setWindowTitle(f"{APP_NAME} — {name}{' *' if self.dirty else ''}")

    def update_title_from_path(self) -> None:
        self.update_title()

    def show_status(self, message: str, timeout: int = 3000) -> None:
        if hasattr(self, "statusBar"):
            self.statusBar().showMessage(message, timeout)

    def update_actions(self) -> None:
        if not hasattr(self, "actions") or not self.actions:
            return
        self.actions["undo"].setEnabled(self.history.can_undo())
        self.actions["redo"].setEnabled(self.history.can_redo())
        items = self.selected_object_items() if hasattr(self, "scene") else []
        enabled = bool(items)
        for k in ("delete", "duplicate", "bring_front", "send_back", "bring_forward", "send_backward"):
            self.actions[k].setEnabled(enabled)
        self.actions["play"].setChecked(self.playing)
        self.actions["loop"].setChecked(self.loop_playback)
        self.actions["grid_toggle"].setChecked(bool(self.project["grid"]["enabled"]))
        self.actions["onion_toggle"].setChecked(bool(self.project["onion"]["enabled"]))

    def update_status_bar(self) -> None:
        if not hasattr(self, "status_tool"):
            return
        self.status_tool.setText(f"Инструмент: {TOOL_NAMES.get(self.current_tool, self.current_tool)}")
        self.status_frame.setText(
            f"Кадр {self.current_frame + 1}/{self.project['frame_count']} · {self.project['fps']:g} FPS"
        )
        self.status_zoom.setText(f"{self.view.zoom}%")
        self.status_selection.setText(f"Выделено: {len(self.selected_object_items())}")

    def on_cursor_moved(self, pos: QPointF) -> None:
        if hasattr(self, "status_coords"):
            self.status_coords.setText(f"X: {int(pos.x())}  Y: {int(pos.y())}")

    def on_zoom_changed(self, percent: int) -> None:
        if hasattr(self, "zoom_slider"):
            with QSignalBlocker(self.zoom_slider):
                self.zoom_slider.setValue(int(percent))
        self.project["ui"]["zoom"] = int(percent)
        if hasattr(self, "status_zoom"):
            self.status_zoom.setText(f"{percent}%")

    def on_scene_selection_changed(self) -> None:
        if not hasattr(self, "properties_panel"):
            return
        items = self.selected_object_items()
        self.properties_panel.refresh_selection(items)
        self.scene.refresh_overlay()
        self.update_actions()
        self.update_status_bar()

    def selected_object_items(self) -> List[ObjectItem]:
        if not hasattr(self, "scene"):
            return []
        return [i for i in self.scene.selectedItems() if isinstance(i, ObjectItem) and i.onion is None]

    def set_tool(self, tool: str) -> None:
        self.current_tool = tool
        if tool in self.tool_actions:
            self.tool_actions[tool].setChecked(True)
        self.view.set_tool(tool)
        self.update_status_bar()

    # ---- слои -----------------------------------------------------------

    def layer_by_id(self, layer_id: str) -> Optional[Dict[str, Any]]:
        for layer in self.project["layers"]:
            if layer["id"] == layer_id:
                return layer
        return None

    def active_layer(self) -> Dict[str, Any]:
        return self.layer_by_id(self.active_layer_id) or self.project["layers"][0]

    def active_layer_index(self) -> int:
        for i, layer in enumerate(self.project["layers"]):
            if layer["id"] == self.active_layer_id:
                return i
        return 0

    def can_edit_active_layer(self) -> bool:
        layer = self.active_layer()
        if layer.get("locked", False):
            self.show_status("Слой заблокирован", 1800)
            return False
        if not layer.get("visible", True):
            self.show_status("Слой скрыт", 1800)
            return False
        return True

    def set_active_layer(self, layer_id: str) -> None:
        if layer_id not in {l["id"] for l in self.project["layers"]}:
            return
        self.active_layer_id = layer_id
        self.project["ui"]["active_layer_id"] = layer_id
        if hasattr(self, "layers_panel"):
            self.layers_panel.refresh()
        if hasattr(self, "timeline_dock"):
            self.timeline_dock.update_markers()
            self.timeline_dock.refresh_controls()
        if hasattr(self, "properties_panel"):
            self.properties_panel.refresh_frame_info()
        self.update_status_bar()

    def add_layer(self) -> None:
        self.push_history()
        layer = new_layer(f"Слой {len(self.project['layers']) + 1}")
        self.project["layers"].insert(self.active_layer_index(), layer)
        self.active_layer_id = layer["id"]
        self.project["ui"]["active_layer_id"] = layer["id"]
        self.mark_dirty()
        self.rebuild_scene()
        self.update_panels()
        self.update_timeline()
        self.show_status("Слой добавлен")

    def delete_layer(self) -> None:
        if len(self.project["layers"]) <= 1:
            QMessageBox.warning(self, APP_NAME, "Нельзя удалить единственный слой.")
            return
        self.push_history()
        idx = self.active_layer_index()
        del self.project["layers"][idx]
        self.active_layer_id = self.project["layers"][min(idx, len(self.project["layers"]) - 1)]["id"]
        self.project["ui"]["active_layer_id"] = self.active_layer_id
        self.mark_dirty()
        self.rebuild_scene()
        self.update_panels()
        self.update_timeline()
        self.show_status("Слой удалён")

    def duplicate_layer(self) -> None:
        self.push_history()
        src = self.active_layer()
        layer = copy.deepcopy(src)
        layer["id"] = uid("layer")
        layer["name"] = src["name"] + " копия"
        reassign_object_ids(layer["frames"].values())
        self.project["layers"].insert(self.active_layer_index(), layer)
        self.active_layer_id = layer["id"]
        self.project["ui"]["active_layer_id"] = layer["id"]
        self.mark_dirty()
        self.rebuild_scene()
        self.update_panels()
        self.update_timeline()
        self.show_status("Слой дублирован")

    def move_layer(self, delta: int) -> None:
        idx = self.active_layer_index()
        new_idx = idx + delta
        if not (0 <= new_idx < len(self.project["layers"])):
            return
        self.push_history()
        layers = self.project["layers"]
        layers[idx], layers[new_idx] = layers[new_idx], layers[idx]
        self.mark_dirty()
        self.rebuild_scene()
        self.update_panels()
        self.update_timeline()
        self.show_status("Порядок слоёв изменён")

    def rename_layer(self, layer_id: Optional[str] = None) -> None:
        layer = self.layer_by_id(layer_id or self.active_layer_id)
        if not layer:
            return
        name, ok = QInputDialog.getText(self, "Слой", "Имя слоя:", QLineEdit.EchoMode.Normal, layer["name"])
        if ok and name.strip():
            self.push_history()
            layer["name"] = name.strip()
            self.mark_dirty()
            self.update_panels()
            self.update_timeline()

    def toggle_layer_visible(self, layer_id: Optional[str] = None) -> None:
        layer = self.layer_by_id(layer_id or self.active_layer_id)
        if not layer:
            return
        self.push_history()
        layer["visible"] = not layer["visible"]
        self.mark_dirty()
        self.rebuild_scene()
        self.update_panels()
        self.update_timeline()
        self.update_actions()

    def toggle_layer_locked(self, layer_id: Optional[str] = None) -> None:
        layer = self.layer_by_id(layer_id or self.active_layer_id)
        if not layer:
            return
        self.push_history()
        layer["locked"] = not layer["locked"]
        self.mark_dirty()
        self.update_panels()
        self.update_timeline()
        self.update_actions()

    def set_layer_opacity(self, value: float, continuous: bool = True) -> None:
        layer = self.active_layer()
        if continuous:
            self.begin_continuous_edit()
        else:
            self.push_history()
        layer["opacity"] = clamp(float(value), 0.0, 1.0)
        self.mark_dirty()
        self.rebuild_scene()
        if hasattr(self, "layers_panel"):
            self.layers_panel.opacity_label.setText(f"Непрозрачность слоя: {int(layer['opacity'] * 100)}%")
        self.timeline_dock.update_markers()

    # ---- документ и настройки ------------------------------------------

    def set_tool_style(self, changes: Dict[str, Any]) -> None:
        self.tool_style.update(changes)
        self.project["tool_style"] = self.tool_style
        self.mark_dirty()
        if hasattr(self, "properties_panel"):
            self.properties_panel.refresh_tool_style()

    def set_stage_size(self, w: int, h: int, continuous: bool = True) -> None:
        if continuous:
            self.begin_continuous_edit()
        else:
            self.push_history()
        self.project["width"] = int(clamp(w, 16, 8192))
        self.project["height"] = int(clamp(h, 16, 8192))
        self.mark_dirty()
        self.rebuild_scene()
        self.update_status_bar()

    def set_fps(self, fps: float, continuous: bool = True) -> None:
        if continuous:
            self.begin_continuous_edit()
        else:
            self.push_history()
        self.project["fps"] = float(clamp(float(fps), 1.0, 120.0))
        self.play_timer.setInterval(max(1, int(1000.0 / self.project["fps"])))
        self.mark_dirty()
        self.timeline_dock.refresh_controls()
        self.properties_panel.refresh_document()
        self.update_status_bar()

    def set_frame_count(self, count: int, continuous: bool = True) -> None:
        if continuous:
            self.begin_continuous_edit()
        else:
            self.push_history()
        self.project["frame_count"] = int(clamp(int(count), 1, 6000))
        if self.current_frame >= self.project["frame_count"]:
            self.current_frame = self.project["frame_count"] - 1
        self.mark_dirty()
        self.update_timeline()
        self.properties_panel.refresh_document()
        self.properties_panel.refresh_frame_info()
        self.rebuild_scene()
        self.update_status_bar()

    def set_background(self, color: str) -> None:
        self.push_history()
        self.project["background"] = str(color)
        self.mark_dirty()
        self.scene.setBackgroundBrush(QBrush(qcolor(color, 1.0)))
        self.rebuild_scene()
        self.properties_panel.refresh_document()
        self.show_status("Фон документа изменён")

    def set_grid_enabled(self, enabled: bool) -> None:
        if self._guard_panel_updates():
            return
        self.begin_continuous_edit()
        self.project["grid"]["enabled"] = bool(enabled)
        self.mark_dirty()
        self.rebuild_scene()
        self.update_actions()
        self.flush_continuous_edit()

    def set_grid_size(self, size: int, continuous: bool = True) -> None:
        if self._guard_panel_updates():
            return
        if continuous:
            self.begin_continuous_edit()
        else:
            self.push_history()
        self.project["grid"]["size"] = int(clamp(int(size), 4, 512))
        self.mark_dirty()
        self.rebuild_scene()

    def set_onion_enabled(self, enabled: bool) -> None:
        if self._guard_panel_updates():
            return
        self.project["onion"]["enabled"] = bool(enabled)
        self.mark_dirty()
        self.rebuild_scene()
        self.timeline_dock.refresh_controls()
        self.update_actions()

    def set_onion_settings(self, prev: int, nxt: int, opacity: float) -> None:
        if self._guard_panel_updates():
            return
        self.project["onion"]["prev"] = int(clamp(int(prev), 0, 5))
        self.project["onion"]["next"] = int(clamp(int(nxt), 0, 5))
        self.project["onion"]["opacity"] = clamp(float(opacity), 0.02, 0.9)
        self.mark_dirty()
        self.rebuild_scene()
        self.timeline_dock.update_markers()

    def set_loop(self, checked: bool) -> None:
        self.loop_playback = bool(checked)
        self.update_actions()
        self.timeline_dock.refresh_controls()

    def _guard_panel_updates(self) -> bool:
        return bool(
            getattr(getattr(self, "properties_panel", None), "_updating", False)
            or getattr(getattr(self, "timeline_dock", None), "_updating", False)
            or getattr(getattr(self, "layers_panel", None), "_updating", False)
        )

    # ---- кадры и tween --------------------------------------------------

    def set_current_frame(self, frame: int, rebuild: bool = True, center: bool = False,
                          silent: bool = False) -> None:
        frame = int(clamp(int(frame), 0, self.project["frame_count"] - 1))
        self.current_frame = frame
        if rebuild:
            self.rebuild_scene()
        if not silent and hasattr(self, "timeline_dock"):
            self.timeline_dock.refresh_controls()
            self.timeline_dock.update_markers()
            if center:
                self.timeline_dock.ensure_frame_visible(frame)
            if hasattr(self, "properties_panel"):
                self.properties_panel.refresh_frame_info()
            self.update_status_bar()
        elif hasattr(self, "timeline_dock"):
            self.timeline_dock.update_markers()

    def playback_tick(self) -> None:
        if not self.playing:
            return
        nxt = self.current_frame + 1
        if nxt >= self.project["frame_count"]:
            if self.loop_playback:
                nxt = 0
            else:
                self.stop_playback()
                return
        self.set_current_frame(nxt, rebuild=True, center=True)

    def toggle_playback(self) -> None:
        if self.playing:
            self.stop_playback()
        else:
            self.start_playback()

    def start_playback(self) -> None:
        if self.current_frame >= self.project["frame_count"] - 1:
            self.set_current_frame(0, rebuild=True)
        self.playing = True
        self.play_timer.setInterval(max(1, int(1000.0 / self.project["fps"])))
        self.play_timer.start()
        self.update_actions()
        self.timeline_dock.refresh_controls()

    def stop_playback(self) -> None:
        self.playing = False
        self.play_timer.stop()
        self.update_actions()
        if hasattr(self, "timeline_dock"):
            self.timeline_dock.refresh_controls()

    def ensure_editable_frame(self, layer_id: Optional[str] = None,
                              frame: Optional[int] = None,
                              create_key: bool = True) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        layer = self.layer_by_id(layer_id or self.active_layer_id)
        if not layer or layer.get("locked", False):
            self.show_status("Слой заблокирован", 1800)
            return None, None
        f = int(clamp(int(frame if frame is not None else self.current_frame), 0, self.project["frame_count"] - 1))
        exact = layer["frames"].get(str(f))
        if exact is not None:
            if create_key and exact["kind"] == "blank":
                exact["kind"] = "key"
            return layer, exact
        objects = effective_objects(layer, f, self.project["frame_count"])
        start_idx, start_frame = previous_keyframe(layer, f)
        old_tween = start_frame.get("tween", "none") if start_frame else "none"
        old_ease = start_frame.get("ease", 0.0) if start_frame else 0.0
        layer["frames"][str(f)] = new_frame(
            "key" if create_key else ("blank" if not objects else "key"),
            objects, old_tween if start_idx is not None else "none", old_ease,
        )
        self.mark_dirty()
        self.timeline_dock.update_all()
        return layer, layer["frames"][str(f)]

    def insert_hold_frame(self) -> None:
        self.push_history()
        f = self.current_frame
        for layer in self.project["layers"]:
            new_frames: Dict[str, Any] = {}
            for key, value in layer["frames"].items():
                try:
                    idx = int(key)
                except (TypeError, ValueError):
                    continue
                if idx >= f:
                    idx += 1
                new_frames[str(idx)] = value
            layer["frames"] = new_frames
        self.project["frame_count"] += 1
        self.mark_dirty()
        self.update_timeline()
        self.rebuild_scene()
        self.show_status(f"Кадр {f + 1} вставлен со сдвигом")

    def insert_keyframe(self, kind: str) -> None:
        if not self.can_edit_active_layer():
            return
        self.push_history()
        layer = self.active_layer()
        f = self.current_frame
        existing = layer["frames"].get(str(f))
        if kind == "blank":
            if existing is not None:
                existing["kind"] = "blank"
                existing["objects"] = []
                existing["tween"] = "none"
                existing["ease"] = 0.0
            else:
                layer["frames"][str(f)] = new_frame("blank")
        else:
            objects = effective_objects(layer, f, self.project["frame_count"])
            start_idx, start_frame = previous_keyframe(layer, f)
            tween = start_frame.get("tween", "none") if start_frame else "none"
            ease = start_frame.get("ease", 0.0) if start_frame else 0.0
            if existing is not None:
                existing["kind"] = "key"
            else:
                layer["frames"][str(f)] = new_frame("key", objects, tween, ease)
        self.mark_dirty()
        self.update_timeline()
        self.rebuild_scene()
        self.properties_panel.refresh_frame_info()
        self.show_status("Пустой ключевой кадр создан" if kind == "blank" else "Ключевой кадр создан")

    def delete_keyframe(self) -> None:
        if not self.can_edit_active_layer():
            return
        layer = self.active_layer()
        key = str(self.current_frame)
        if key not in layer["frames"]:
            self.show_status("Здесь нет ключевого кадра", 1600)
            return
        self.push_history()
        del layer["frames"][key]
        if not layer["frames"]:
            layer["frames"]["0"] = new_frame("blank")
        self.mark_dirty()
        self.update_timeline()
        self.rebuild_scene()
        self.properties_panel.refresh_frame_info()
        self.show_status("Ключевой кадр очищен")

    def remove_frame_shift(self) -> None:
        if self.project["frame_count"] <= 1:
            QMessageBox.information(self, APP_NAME, "В проекте должен остаться хотя бы один кадр.")
            return
        self.push_history()
        f = self.current_frame
        for layer in self.project["layers"]:
            new_frames: Dict[str, Any] = {}
            for key, value in layer["frames"].items():
                try:
                    idx = int(key)
                except (TypeError, ValueError):
                    continue
                if idx == f:
                    continue
                if idx > f:
                    idx -= 1
                new_frames[str(idx)] = value
            layer["frames"] = new_frames or {"0": new_frame("blank")}
        self.project["frame_count"] = max(1, self.project["frame_count"] - 1)
        self.current_frame = int(clamp(self.current_frame, 0, self.project["frame_count"] - 1))
        self.mark_dirty()
        self.update_timeline()
        self.rebuild_scene()
        self.show_status("Кадр удалён со сдвигом")

    def duplicate_keyframe(self) -> None:
        if not self.can_edit_active_layer():
            return
        self.push_history()
        layer = self.active_layer()
        f = self.current_frame
        objects = effective_objects(layer, f, self.project["frame_count"])
        target = f + 1
        if target >= self.project["frame_count"]:
            self.project["frame_count"] = target + 1
        layer["frames"][str(target)] = new_frame("key" if objects else "blank", objects)
        self.mark_dirty()
        self.update_timeline()
        self.rebuild_scene()
        self.show_status("Ключевой кадр дублирован")

    def set_tween(self, kind: str) -> None:
        if not self.can_edit_active_layer():
            return
        layer = self.active_layer()
        idx, frame = previous_keyframe(layer, self.current_frame)
        if idx is None or frame is None:
            QMessageBox.information(self, APP_NAME, "Сначала создайте ключевой кадр.")
            return
        self.push_history()
        if kind in ("motion", "classic") and next_keyframe_index(layer, idx) is None:
            end = min(self.project["frame_count"] - 1, idx + max(1, int(self.project["fps"])))
            if end <= idx:
                end = idx + 1
                self.project["frame_count"] = max(self.project["frame_count"], end + 1)
            layer["frames"][str(end)] = new_frame("key", frame.get("objects", []))
        frame["tween"] = kind if kind in ("motion", "classic") else "none"
        if kind == "none":
            frame["ease"] = 0.0
        self.mark_dirty()
        self.update_timeline()
        self.rebuild_scene()
        self.properties_panel.refresh_frame_info()
        self.show_status({"motion": "Motion Tween", "classic": "Classic Tween", "none": "Tween удалён"}[kind])

    def set_ease(self, value: float, continuous: bool = True) -> None:
        if self._guard_panel_updates():
            return
        idx, frame = previous_keyframe(self.active_layer(), self.current_frame)
        if frame is None:
            return
        if continuous:
            self.begin_continuous_edit()
        else:
            self.push_history()
        frame["ease"] = clamp(float(value), -1.0, 1.0)
        self.mark_dirty()
        self.rebuild_scene()
        self.timeline_dock.update_markers()

    # ---- объекты --------------------------------------------------------

    def refresh_symbol_map(self) -> None:
        self.symbol_map = {s["id"]: s for s in self.project.get("symbols", [])}

    def rebuild_scene(self) -> None:
        if hasattr(self, "view"):
            self.view.cancel_current_path()
        selected_ids = {i.object_data.get("id") for i in self.selected_object_items()}
        self.scene.blockSignals(True)
        try:
            self.scene.clear()
            self.scene.overlay = None
            self.scene.grid_item = None
            self.scene.artboard_frame = None
            self.object_items = []
            w, h = self.project["width"], self.project["height"]
            self.scene.setSceneRect(0, 0, w, h)
            self.scene.setBackgroundBrush(QBrush(qcolor(self.project["background"], 1.0)))

            grid = GridItem(w, h, int(self.project["grid"]["size"]))
            grid.setVisible(bool(self.project["grid"]["enabled"]))
            self.scene.addItem(grid)
            self.scene.grid_item = grid

            onion = self.project["onion"]
            if onion["enabled"]:
                for layer_idx, layer in enumerate(self.project["layers"]):
                    if not layer.get("visible", True):
                        continue
                    for direction, count, color in (
                        (-1, int(onion["prev"]), QColor("#ff6b6b")),
                        (1, int(onion["next"]), QColor("#4dd2ff")),
                    ):
                        for offset in range(1, count + 1):
                            f = self.current_frame + direction * offset
                            if f < 0 or f >= self.project["frame_count"]:
                                continue
                            alpha = clamp(float(onion["opacity"]) / (1.0 + (offset - 1) * 0.6), 0.04, 0.85)
                            for obj_idx, obj in enumerate(effective_objects(layer, f, self.project["frame_count"])):
                                item = ObjectItem(
                                    obj, self.symbol_map, layer["id"], float(layer.get("opacity", 1.0)),
                                    {"color": color, "width": 1.6, "alpha": alpha},
                                )
                                item.setZValue(-5000 + layer_idx * 20 + obj_idx + (0 if direction < 0 else 5))
                                self.scene.addItem(item)

            for layer_idx, layer in enumerate(self.project["layers"]):
                if not layer.get("visible", True):
                    continue
                objects = effective_objects(layer, self.current_frame, self.project["frame_count"])
                z_base = (len(self.project["layers"]) - layer_idx) * 1000
                for obj_idx, obj in enumerate(objects):
                    item = ObjectItem(obj, self.symbol_map, layer["id"], float(layer.get("opacity", 1.0)))
                    item.setZValue(z_base + obj_idx)
                    self.scene.addItem(item)
                    self.object_items.append(item)
                    if obj.get("id") in selected_ids:
                        layer_obj = self.layer_by_id(layer["id"])
                        if layer_obj and not layer_obj.get("locked", False):
                            item.setSelected(True)

            frame_item = ArtboardFrameItem(w, h)
            self.scene.addItem(frame_item)
            self.scene.artboard_frame = frame_item
            overlay = TransformOverlay(self.view)
            self.scene.addItem(overlay)
            self.scene.overlay = overlay
        finally:
            self.scene.blockSignals(False)
        self.on_scene_selection_changed()
        self.update_status_bar()

    def rebuild_all(self) -> None:
        self.refresh_symbol_map()
        self.tool_style = self.project["tool_style"]
        self.active_layer_id = self.project["ui"]["active_layer_id"]
        if not self.layer_by_id(self.active_layer_id):
            self.active_layer_id = self.project["layers"][0]["id"]
        self.current_frame = int(clamp(self.current_frame, 0, self.project["frame_count"] - 1))
        self.scene.setSceneRect(0, 0, self.project["width"], self.project["height"])
        self.scene.setBackgroundBrush(QBrush(qcolor(self.project["background"], 1.0)))
        if hasattr(self, "timeline_dock"):
            self.timeline_dock.frame_width = int(self.project["ui"]["frame_width"])
            self.timeline_dock.update_all()
        self.rebuild_scene()
        self.update_panels()
        self.update_actions()
        self.update_title()
        self.update_status_bar()

    def update_panels(self) -> None:
        if hasattr(self, "properties_panel"):
            self.properties_panel.refresh_all()
        if hasattr(self, "library_panel"):
            self.library_panel.refresh()
        if hasattr(self, "layers_panel"):
            self.layers_panel.refresh()

    def update_timeline(self) -> None:
        if hasattr(self, "timeline_dock"):
            self.timeline_dock.update_all()
        if hasattr(self, "properties_panel"):
            self.properties_panel.refresh_frame_info()

    def add_object(self, obj: Dict[str, Any], push: bool = True, select: bool = True) -> None:
        if not self.can_edit_active_layer():
            return
        if push:
            self.push_history()
        layer, frame = self.ensure_editable_frame(create_key=True)
        if layer is None or frame is None:
            return
        frame["objects"].append(copy.deepcopy(obj))
        frame["kind"] = "key"
        self.mark_dirty()
        self.rebuild_scene()
        if select:
            self.select_object_ids({obj["id"]})
        self.show_status(f"Создан объект: {obj.get('name', obj.get('type'))}", 1600)

    def commit_items(self, items: List[ObjectItem]) -> None:
        if not items:
            return
        by_layer: Dict[str, List[Dict[str, Any]]] = {}
        for item in items:
            by_layer.setdefault(item.layer_id, []).append(copy.deepcopy(item.object_data))
        for layer_id, objects in by_layer.items():
            layer, frame = self.ensure_editable_frame(layer_id, create_key=True)
            if layer is None or frame is None:
                continue
            by_id = {o["id"]: o for o in objects}
            for i, existing in enumerate(frame["objects"]):
                if existing["id"] in by_id:
                    frame["objects"][i] = by_id.pop(existing["id"])
            for obj in by_id.values():
                frame["objects"].append(obj)
            frame["kind"] = "key"
        self.mark_dirty()
        self.rebuild_scene()

    def update_selected_objects(self, changes: Dict[str, Any], continuous: bool = True) -> None:
        items = self.selected_object_items()
        if not items or getattr(self.properties_panel, "_updating", False):
            return
        if continuous:
            self.begin_continuous_edit()
        else:
            self.push_history()
        for item in items:
            apply_changes_to_data(item.object_data, changes)
            item.refresh()
        self.commit_items(items)
        self.scene.refresh_overlay()

    def fill_object_at(self, pos: QPointF) -> None:
        candidates = []
        for item in self.object_items:
            layer = self.layer_by_id(item.layer_id)
            if layer and layer.get("locked", False):
                continue
            if item.sceneBoundingRect().contains(pos) and item.shape().contains(pos):
                candidates.append(item)
        if not candidates:
            self.show_status("Под курсором нет объекта для заливки", 1800)
            return
        item = max(candidates, key=lambda i: i.zValue())
        if item.object_data.get("type") == "raster":
            self.show_status("Растровый мазок нельзя залить: используйте кисть", 2200)
            return
        self.push_history()
        item.object_data["fill"] = self.tool_style["fill"]
        item.refresh()
        self.commit_items([item])
        self.show_status("Заливка применена")

    def apply_eraser(self, points: List[QPointF], width: float) -> None:
        if not self.can_edit_active_layer():
            return
        self.push_history()
        layer, frame = self.ensure_editable_frame(create_key=True)
        if layer is None or frame is None:
            return
        changed = apply_eraser_to_objects(frame["objects"], points, width, self.symbol_map)
        if not changed:
            self.history.discard_last()
            self.show_status("Ластик не задел объекты", 1400)
        else:
            self.mark_dirty()
            self.rebuild_scene()
            self.show_status("Ластик применён")

    def select_object_ids(self, ids: set) -> None:
        self.scene.blockSignals(True)
        try:
            for item in self.object_items:
                item.setSelected(item.object_data.get("id") in ids)
        finally:
            self.scene.blockSignals(False)
        self.on_scene_selection_changed()

    def select_all(self) -> None:
        self.scene.blockSignals(True)
        try:
            for item in self.object_items:
                layer = self.layer_by_id(item.layer_id)
                item.setSelected(bool(layer and not layer.get("locked", False)))
        finally:
            self.scene.blockSignals(False)
        self.on_scene_selection_changed()

    def deselect_all(self) -> None:
        self.scene.clearSelection()

    def delete_selected_objects(self) -> None:
        items = self.selected_object_items()
        if not items:
            return
        self.push_history()
        ids_by_layer: Dict[str, set] = {}
        for item in items:
            ids_by_layer.setdefault(item.layer_id, set()).add(item.object_data["id"])
        for layer_id, ids in ids_by_layer.items():
            layer, frame = self.ensure_editable_frame(layer_id, create_key=True)
            if layer is None or frame is None:
                continue
            frame["objects"] = [o for o in frame["objects"] if o["id"] not in ids]
            frame["kind"] = "key" if frame["objects"] else "blank"
        self.mark_dirty()
        self.rebuild_scene()
        self.show_status("Объекты удалены")

    def duplicate_selected_objects(self) -> None:
        items = self.selected_object_items()
        if not items:
            return
        self.push_history()
        new_ids = set()
        by_layer: Dict[str, List[Dict[str, Any]]] = {}
        for item in items:
            d = copy.deepcopy(item.object_data)
            d["id"] = uid("obj")
            d["x"] = float(d.get("x", 0.0)) + 20
            d["y"] = float(d.get("y", 0.0)) + 20
            d["name"] = str(d.get("name", "Объект")) + " копия"
            new_ids.add(d["id"])
            by_layer.setdefault(item.layer_id, []).append(d)
        for layer_id, objects in by_layer.items():
            layer, frame = self.ensure_editable_frame(layer_id, create_key=True)
            if layer is None or frame is None:
                continue
            frame["objects"].extend(objects)
            frame["kind"] = "key"
        self.mark_dirty()
        self.rebuild_scene()
        self.select_object_ids(new_ids)
        self.show_status("Объекты дублированы")

    def reorder_selected(self, mode: str) -> None:
        items = self.selected_object_items()
        if not items:
            return
        self.push_history()
        by_layer: Dict[str, set] = {}
        for item in items:
            by_layer.setdefault(item.layer_id, set()).add(item.object_data["id"])
        for layer_id, ids in by_layer.items():
            layer, frame = self.ensure_editable_frame(layer_id, create_key=True)
            if layer is None or frame is None:
                continue
            objects = frame["objects"]
            if mode == "front":
                frame["objects"] = [o for o in objects if o["id"] not in ids] + [o for o in objects if o["id"] in ids]
            elif mode == "back":
                frame["objects"] = [o for o in objects if o["id"] in ids] + [o for o in objects if o["id"] not in ids]
            elif mode == "forward":
                for i in range(len(objects) - 2, -1, -1):
                    if objects[i]["id"] in ids and objects[i + 1]["id"] not in ids:
                        objects[i], objects[i + 1] = objects[i + 1], objects[i]
            elif mode == "backward":
                for i in range(1, len(objects)):
                    if objects[i]["id"] in ids and objects[i - 1]["id"] not in ids:
                        objects[i], objects[i - 1] = objects[i - 1], objects[i]
            frame["kind"] = "key"
        self.mark_dirty()
        self.rebuild_scene()
        self.show_status("Порядок объектов изменён")

    def bring_to_front(self) -> None:
        self.reorder_selected("front")

    def send_to_back(self) -> None:
        self.reorder_selected("back")

    def bring_forward(self) -> None:
        self.reorder_selected("forward")

    def send_backward(self) -> None:
        self.reorder_selected("backward")

    # ---- библиотека -----------------------------------------------------

    def create_symbol_from_selection(self) -> None:
        items = self.selected_object_items()
        if not items:
            QMessageBox.information(self, APP_NAME, "Выделите один или несколько объектов на холсте.")
            return
        rect = QRectF()
        for item in items:
            br = item.sceneBoundingRect()
            rect = br if rect.isNull() else rect.united(br)
        objects = []
        for item in items:
            d = copy.deepcopy(item.object_data)
            d["x"] = float(d.get("x", 0.0)) - rect.left()
            d["y"] = float(d.get("y", 0.0)) - rect.top()
            objects.append(d)
        self.push_history()
        sym = {
            "id": uid("sym"),
            "name": f"Символ {len(self.project['symbols']) + 1}",
            "width": max(1.0, rect.width()),
            "height": max(1.0, rect.height()),
            "objects": objects,
        }
        self.project["symbols"].append(sym)
        self.refresh_symbol_map()
        self.mark_dirty()
        self.library_panel.refresh()
        self.show_status(f"Создан символ «{sym['name']}»")
        return sym

    def place_symbol(self, symbol_id: str, pos: Optional[QPointF] = None) -> None:
        sym = self.symbol_map.get(symbol_id)
        if not sym:
            self.show_status("Символ не найден", 1800)
            return
        if pos is None:
            pos = QPointF(self.project["width"] / 2.0, self.project["height"] / 2.0)
        obj = symbol_instance_object(sym, pos, self.tool_style)
        self.add_object(obj, push=True, select=True)

    def import_png_as_symbol(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Импорт растрового изображения", self.last_dir,
            "Изображения (*.png *.jpg *.jpeg *.bmp *.webp *.gif);;Все файлы (*.*)"
        )
        if not path:
            return
        self.last_dir = os.path.dirname(path)
        img = QImage(path)
        if img.isNull():
            QMessageBox.warning(self, APP_NAME, "Не удалось открыть изображение.")
            return
        img = img.convertToFormat(QImage.Format.Format_ARGB32)
        self.push_history()
        raster = make_object("raster", 0, 0, os.path.basename(path), {"opacity": 1.0})
        raster["image"] = qimage_to_base64(img)
        raster["w"], raster["h"] = float(img.width()), float(img.height())
        raster["rect"] = [0.0, 0.0, float(img.width()), float(img.height())]
        finalize_object(raster)
        sym = {
            "id": uid("sym"),
            "name": os.path.splitext(os.path.basename(path))[0],
            "width": float(img.width()),
            "height": float(img.height()),
            "objects": [raster],
        }
        self.project["symbols"].append(sym)
        self.refresh_symbol_map()
        self.library_panel.refresh()
        pos = QPointF(self.project["width"] / 2.0, self.project["height"] / 2.0)
        obj = symbol_instance_object(sym, pos, self.tool_style)
        self.add_object(obj, push=False, select=True)
        self.mark_dirty()
        self.show_status("PNG импортирован как символ")

    def rename_symbol(self, symbol_id: str) -> None:
        sym = self.symbol_map.get(symbol_id)
        if not sym:
            return
        name, ok = QInputDialog.getText(self, "Библиотека", "Имя символа:", QLineEdit.EchoMode.Normal, sym["name"])
        if ok and name.strip():
            self.push_history()
            sym["name"] = name.strip()
            for layer in self.project["layers"]:
                for frame in layer["frames"].values():
                    for obj in frame["objects"]:
                        if obj.get("type") == "symbol" and obj.get("symbol_id") == symbol_id:
                            obj["name"] = sym["name"]
            self.mark_dirty()
            self.refresh_symbol_map()
            self.library_panel.refresh()
            self.rebuild_scene()

    def delete_symbol(self, symbol_id: str) -> None:
        sym = self.symbol_map.get(symbol_id)
        if not sym:
            return
        res = QMessageBox.question(
            self, APP_NAME, f"Удалить символ «{sym['name']}» и все его экземпляры?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if res != QMessageBox.StandardButton.Yes:
            return
        self.push_history()
        self.project["symbols"] = [s for s in self.project["symbols"] if s["id"] != symbol_id]
        for layer in self.project["layers"]:
            for frame in layer["frames"].values():
                frame["objects"] = [
                    o for o in frame["objects"]
                    if not (o.get("type") == "symbol" and o.get("symbol_id") == symbol_id)
                ]
        self.refresh_symbol_map()
        self.mark_dirty()
        self.library_panel.refresh()
        self.rebuild_scene()
        self.show_status("Символ удалён")

    # ---- файлы проекта --------------------------------------------------

    def new_project(self) -> None:
        self.flush_continuous_edit()
        if self.dirty and not self.confirm_discard():
            return
        self.stop_playback()
        self.project = create_default_project()
        self.tool_style = self.project["tool_style"]
        self.current_frame = 0
        self.active_layer_id = self.project["ui"]["active_layer_id"]
        self.current_path = None
        self.history.reset(copy.deepcopy(self.project))
        self.set_dirty(False)
        self.rebuild_all()
        self.view.fit_to_window()
        self.show_status("Создан новый проект")

    def save_project(self) -> bool:
        if not self.current_path:
            return self.save_project_as()
        return self._write_project(self.current_path)

    def save_project_as(self) -> bool:
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить проект", self.last_dir, "Animate Studio JSON (*.json);;Все файлы (*.*)"
        )
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        ok = self._write_project(path)
        if ok:
            self.current_path = path
            self.last_dir = os.path.dirname(path)
            self.project["name"] = os.path.splitext(os.path.basename(path))[0]
            self.update_title()
        return ok

    def _write_project(self, path: str) -> bool:
        self.flush_continuous_edit()
        self.project["playhead"] = self.current_frame
        self.project["ui"]["active_layer_id"] = self.active_layer_id
        self.project["ui"]["zoom"] = int(self.view.zoom)
        self.project["ui"]["frame_width"] = int(self.timeline_dock.frame_width)
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self.project, fh, ensure_ascii=False, indent=2)
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, f"Не удалось сохранить проект:\n{exc}")
            return False
        self.set_dirty(False)
        self.show_status(f"Проект сохранён: {path}", 4000)
        return True

    def open_project(self) -> None:
        self.flush_continuous_edit()
        if self.dirty and not self.confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Открыть проект", self.last_dir, "Animate Studio JSON (*.json);;Все файлы (*.*)"
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            project = normalize_project(data)
        except Exception as exc:
            QMessageBox.critical(self, APP_NAME, f"Не удалось открыть проект:\n{exc}")
            return
        self.stop_playback()
        self.project = project
        self.tool_style = self.project["tool_style"]
        self.current_path = path
        self.last_dir = os.path.dirname(path)
        self.current_frame = int(self.project.get("playhead", 0))
        self.active_layer_id = self.project["ui"]["active_layer_id"]
        self.history.reset(copy.deepcopy(self.project))
        self.set_dirty(False)
        self.rebuild_all()
        self.view.fit_to_window()
        self.show_status(f"Проект открыт: {path}", 4000)

    # ---- рендер и экспорт ----------------------------------------------

    def render_frame_pil(self, frame: int, silent: bool = True) -> Image.Image:
        self.set_current_frame(frame, rebuild=True, silent=silent)
        w, h = int(self.project["width"]), int(self.project["height"])
        old_brush = self.scene.backgroundBrush()
        hidden: List[QGraphicsItem] = []
        for item in self.scene.items():
            if getattr(item, "no_export", False):
                if item.isVisible():
                    hidden.append(item)
                    item.setVisible(False)
        self.scene.setBackgroundBrush(QBrush(Qt.BrushStyle.NoBrush))
        img = QImage(w, h, QImage.Format.Format_ARGB32)
        img.fill(qcolor(self.project["background"], 1.0))
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        try:
            self.scene.render(
                painter,
                QRectF(0, 0, w, h),
                QRectF(0, 0, w, h),
                Qt.AspectRatioMode.IgnoreAspectRatio,
            )
        finally:
            painter.end()
            for item in hidden:
                item.setVisible(True)
            self.scene.setBackgroundBrush(old_brush)
        return qimage_to_pil(img)

    def _background_rgb(self) -> Tuple[int, int, int]:
        c = qcolor(self.project["background"], 1.0)
        if c.alpha() == 0:
            return (255, 255, 255)
        return (c.red(), c.green(), c.blue())

    def export_mp4(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт MP4", self.last_dir, "MP4 Video (*.mp4);;Все файлы (*.*)"
        )
        if not path:
            return
        if not path.lower().endswith(".mp4"):
            path += ".mp4"
        self.last_dir = os.path.dirname(path)
        original = self.current_frame
        self.stop_playback()
        fps = float(self.project["fps"])
        frames = int(self.project["frame_count"])
        out_w = int(self.project["width"] + self.project["width"] % 2)
        out_h = int(self.project["height"] + self.project["height"] % 2)
        bg = self._background_rgb()
        progress = QProgressDialog("Рендер видео…", "Отмена", 0, frames, self)
        progress.setWindowTitle("Экспорт MP4")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        success = False
        error_text = ""
        try:
            if cv2 is not None and np is not None:
                writer = None
                try:
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    writer = cv2.VideoWriter(path, fourcc, fps, (out_w, out_h))
                    if writer.isOpened():
                        for f in range(frames):
                            if progress.wasCanceled():
                                break
                            pil = self.render_frame_pil(f)
                            rgb = flatten_rgba(pil, bg, (out_w, out_h))
                            bgr = cv2.cvtColor(np.ascontiguousarray(np.asarray(rgb)), cv2.COLOR_RGB2BGR)
                            writer.write(bgr)
                            progress.setValue(f + 1)
                            QApplication.processEvents()
                        success = not progress.wasCanceled()
                    else:
                        error_text = "OpenCV не смог открыть MP4-писатель."
                except Exception as exc:
                    error_text = f"OpenCV: {exc}"
                finally:
                    if writer is not None:
                        writer.release()
                if success:
                    self.show_status(f"MP4 экспортирован: {path}", 5000)
                    return
                if os.path.exists(path) and not progress.wasCanceled():
                    try:
                        os.remove(path)
                    except OSError:
                        pass

            if imageio is not None and np is not None:
                writer = None
                for kwargs in (
                    {"codec": "libx264", "quality": 8, "macro_block_size": 2, "ffmpeg_log_level": "error"},
                    {"codec": "mpeg4", "quality": 8, "macro_block_size": 2, "ffmpeg_log_level": "error"},
                ):
                    try:
                        writer = imageio.get_writer(path, fps=fps, **kwargs)
                        for f in range(frames):
                            if progress.wasCanceled():
                                break
                            pil = self.render_frame_pil(f)
                            rgb = flatten_rgba(pil, bg, (out_w, out_h))
                            writer.append_data(np.asarray(rgb))
                            progress.setValue(f + 1)
                            QApplication.processEvents()
                        writer.close()
                        writer = None
                        success = not progress.wasCanceled()
                        if success:
                            break
                    except Exception as exc:
                        error_text += f"\nImageIO: {exc}"
                        if writer is not None:
                            try:
                                writer.close()
                            except Exception:
                                pass
                            writer = None
                        if os.path.exists(path):
                            try:
                                os.remove(path)
                            except OSError:
                                pass
                if success:
                    self.show_status(f"MP4 экспортирован через ImageIO: {path}", 5000)
                    return

            if not progress.wasCanceled():
                QMessageBox.critical(
                    self, APP_NAME,
                    "Не удалось записать MP4. Установите opencv-python или imageio + imageio-ffmpeg.\n"
                    + error_text.strip(),
                )
        except Exception as exc:
            traceback.print_exc()
            QMessageBox.critical(self, APP_NAME, f"Ошибка экспорта MP4:\n{exc}")
        finally:
            progress.close()
            QApplication.restoreOverrideCursor()
            self.set_current_frame(original, rebuild=True)
            self.timeline_dock.update_all()

    def _gif_frames(self, pil_frames: List[Image.Image], bg: Tuple[int, int, int]) -> List[Image.Image]:
        if np is None:
            return [flatten_rgba(f, bg).quantize(colors=128) for f in pil_frames]
        first_rgb = flatten_rgba(pil_frames[0], bg)
        palette = first_rgb.quantize(colors=255)
        pal_data = list(palette.getpalette() or [])
        pal_data = pal_data[:255 * 3]
        pal_data += [0, 0, 0] * (256 - len(pal_data) // 3)
        global_palette = Image.new("P", (1, 1))
        global_palette.putpalette(pal_data)
        result: List[Image.Image] = []
        for frame in pil_frames:
            rgba = np.array(frame.convert("RGBA"), copy=True)
            alpha = rgba[..., 3:4].astype(np.float32) / 255.0
            bg_arr = np.array(bg, dtype=np.float32).reshape((1, 1, 3))
            rgb = (rgba[..., :3].astype(np.float32) * alpha + bg_arr * (1.0 - alpha)).astype(np.uint8)
            mask = rgba[..., 3] < 16
            pal_img = Image.fromarray(rgb, "RGB").quantize(
                palette=global_palette, dither=Image.Dither.FLOYDSTEINBERG
            )
            arr = np.array(pal_img, copy=True)
            arr[mask] = 255
            out = Image.fromarray(arr, mode="P")
            out.putpalette(pal_data)
            out.info["transparency"] = 255
            result.append(out)
        return result

    def export_gif(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Экспорт анимированного GIF", self.last_dir, "GIF Animation (*.gif);;Все файлы (*.*)"
        )
        if not path:
            return
        if not path.lower().endswith(".gif"):
            path += ".gif"
        self.last_dir = os.path.dirname(path)
        original = self.current_frame
        self.stop_playback()
        frames = int(self.project["frame_count"])
        progress = QProgressDialog("Рендер GIF…", "Отмена", 0, frames, self)
        progress.setWindowTitle("Экспорт GIF")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            pil_frames: List[Image.Image] = []
            for f in range(frames):
                if progress.wasCanceled():
                    return
                pil_frames.append(self.render_frame_pil(f))
                progress.setValue(f + 1)
                QApplication.processEvents()
            gif_frames = self._gif_frames(pil_frames, self._background_rgb())
            duration = max(1, int(round(1000.0 / float(self.project["fps"]))))
            gif_frames[0].save(
                path, save_all=True, append_images=gif_frames[1:],
                duration=duration, loop=0, disposal=2,
                transparency=255, background=255, optimize=False,
            )
            self.show_status(f"GIF экспортирован: {path}", 5000)
        except Exception as exc:
            traceback.print_exc()
            QMessageBox.critical(self, APP_NAME, f"Ошибка экспорта GIF:\n{exc}")
        finally:
            progress.close()
            QApplication.restoreOverrideCursor()
            self.set_current_frame(original, rebuild=True)
            self.timeline_dock.update_all()

    def export_png_sequence(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Папка для PNG-кадров", self.last_dir)
        if not folder:
            return
        base, ok = QInputDialog.getText(self, "PNG-секвенция", "Префикс файлов:", QLineEdit.EchoMode.Normal, "frame")
        if not ok:
            return
        base = "".join(c if c.isalnum() or c in " _-" else "_" for c in base.strip()) or "frame"
        self.last_dir = folder
        original = self.current_frame
        self.stop_playback()
        frames = int(self.project["frame_count"])
        progress = QProgressDialog("Рендер PNG-кадров…", "Отмена", 0, frames, self)
        progress.setWindowTitle("Экспорт PNG")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        QApplication.setOverrideCursor(QCursor(Qt.CursorShape.WaitCursor))
        try:
            for f in range(frames):
                if progress.wasCanceled():
                    return
                pil = self.render_frame_pil(f)
                pil.save(os.path.join(folder, f"{base}_{f + 1:04d}.png"), "PNG")
                progress.setValue(f + 1)
                QApplication.processEvents()
            self.show_status(f"PNG-секвенция экспортирована: {folder}", 5000)
        except Exception as exc:
            traceback.print_exc()
            QMessageBox.critical(self, APP_NAME, f"Ошибка экспорта PNG:\n{exc}")
        finally:
            progress.close()
            QApplication.restoreOverrideCursor()
            self.set_current_frame(original, rebuild=True)
            self.timeline_dock.update_all()

    # ---- контекстное меню и диалоги ------------------------------------

    def show_timeline_context_menu(self, global_pos: QPoint, frame: int, layer_id: str) -> None:
        self.set_current_frame(frame, rebuild=True)
        self.set_active_layer(layer_id)
        menu = QMenu(self)
        for k in ("insert_frame", "keyframe", "blank_keyframe", "duplicate_keyframe"):
            menu.addAction(self.actions[k])
        menu.addSeparator()
        for k in ("motion_tween", "classic_tween", "remove_tween"):
            menu.addAction(self.actions[k])
        menu.addSeparator()
        for k in ("remove_keyframe", "remove_frame_shift"):
            menu.addAction(self.actions[k])
        layer_menu = menu.addMenu("Слой")
        for k in ("add_layer", "duplicate_layer", "delete_layer", "rename_layer",
                  "toggle_visible", "toggle_locked", "layer_up", "layer_down"):
            layer_menu.addAction(self.actions[k])
        menu.exec(global_pos)

    def guide_dialog(self) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Гайд по использованию Animate Studio")
        dlg.resize(900, 660)
        lay = QVBoxLayout(dgld := dlg)
        lay.setContentsMargins(10, 10, 10, 10)
        browser = QTextBrowser(dlg)
        browser.setOpenExternalLinks(True)
        browser.setStyleSheet(
            "QTextBrowser { background: #10141b; color: #dce6f5; border: 1px solid #313b4d;"
            " border-radius: 6px; padding: 14px; font-size: 10.5pt; }"
        )
        browser.setHtml(GUIDE_HTML)
        lay.addWidget(browser)
        btns = QHBoxLayout()
        btns.addStretch(1)
        close = QPushButton("Закрыть")
        close.setMinimumWidth(120)
        close.clicked.connect(dlg.accept)
        btns.addWidget(close)
        lay.addLayout(btns)
        dlg.exec()

    def about_dialog(self) -> None:
        QMessageBox.about(
            self, "О программе",
            f"<h2>{APP_NAME} {APP_VERSION}</h2>"
            "<p>Десктопный редактор 2D-анимации и векторной графики.</p>"
            "<p>PyQt6 · QGraphicsScene · Pillow · OpenCV / ImageIO</p>"
            "<p>Поддерживаются ключевые кадры, Motion/Classic Tween, калька, слои, "
            "символы, экспорт MP4/GIF/PNG и проекты JSON.</p>",
        )

    def shortcuts_dialog(self) -> None:
        QMessageBox.information(
            self, "Горячие клавиши",
            "V — выделение · Q — трансформация · B — кисть · P — перо · R — прямоугольник\n"
            "E — эллипс · L — линия · G — полигон · K — заливка · X — ластик · T — текст\n"
            "Enter — завершить перо/полигон · Esc — отменить построение\n"
            "F5 — вставить кадр · F6 — ключевой кадр · F7 — пустой ключевой кадр\n"
            "F8 — Motion Tween · F9 — Classic Tween · F10 — убрать tween\n"
            ", / . — предыдущий / следующий кадр · Пробел — воспроизведение\n"
            "Ctrl+Z / Ctrl+Y — отмена / повтор · Ctrl+D — дублировать · Delete — удалить\n"
            "Ctrl+колесо — масштаб · Средняя кнопка — панорамирование\n"
            "Shift при рисовании — квадрат/круг/угол 45°, при повороте — шаг 15°\n"
            "Alt при рисовании — временно отключить привязку к сетке",
        )


# ---------------------------------------------------------------------------
# Точка входа
# ---------------------------------------------------------------------------

def main() -> None:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")
    app.setPalette(dark_palette())
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(DARK_QSS)
    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    if "--guide" in sys.argv:
        QTimer.singleShot(350, win.guide_dialog)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
