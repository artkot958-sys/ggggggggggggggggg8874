#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Animate Studio Mobile — 2D-аниматор и векторный редактор для Android.

Порт настольной версии Animate Studio на Kivy:
  * холст: кисть, ластик, прямоугольник, эллипс, линия, заливка, текст;
  * цвета заливки/обводки, толщина, прозрачность, поворот и масштаб объектов;
  * слои: добавление, порядок, видимость, прозрачность;
  * таймлайн: кадры, ключевые/пустые кадры, авто-интерполяция движения (tween),
    onion skinning (калька), настройка FPS, воспроизведение;
  * экспорт: анимированный GIF и секвенция PNG (Pillow);
  * проекты JSON, отмена/повтор, встроенный гайд.
"""
import json
import math
import os
import sys
import time
import traceback
import uuid

# ---------------------------------------------------------------------------
# Аварийный журнал: любое падение (в т.ч. на импортах) пишется в файл,
# чтобы диагностика была доступна даже без logcat.
# ---------------------------------------------------------------------------

def _crash_log_paths():
    paths = []
    for base in (
        os.environ.get("ANDROID_PRIVATE") or "",
        os.environ.get("ANDROID_ARGUMENT") or "",
        os.getcwd(),
        "/sdcard",
        "/storage/emulated/0",
        "/storage/emulated/0/Download",
        os.path.expanduser("~"),
    ):
        if base:
            try:
                paths.append(os.path.join(base, "AnimateStudio-crash.log"))
            except Exception:
                pass
    return paths


def _write_crash_log(text):
    for path in _crash_log_paths():
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
        except Exception:
            pass


def _crash_hook(exc_type, exc_value, exc_tb):
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    _write_crash_log(text)
    try:
        sys.__excepthook__(exc_type, exc_value, exc_tb)
    except Exception:
        pass


sys.excepthook = _crash_hook
try:
    threading = __import__("threading")
    threading.excepthook = lambda args: _crash_hook(
        args.exc_type, args.exc_value, args.exc_traceback)
except Exception:
    pass

from kivy.config import Config

# На Android размер окна задаёт система, принудительный 1280x720 вреден.
if os.environ.get("ANDROID_ARGUMENT") is None and not os.environ.get("ANDROID_PRIVATE"):
    Config.set("graphics", "width", "1280")
    Config.set("graphics", "height", "720")
    Config.set("graphics", "resizable", "1")

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, Line, Ellipse as KEllipse, Rectangle, PushMatrix, PopMatrix, Scale, Translate
from kivy.metrics import dp
from kivy.properties import ListProperty, NumericProperty, ObjectProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.colorpicker import ColorPicker
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.togglebutton import ToggleButton
from kivy.uix.widget import Widget
from kivy.uix.textinput import TextInput
from kivy.utils import platform


def get_color_from_hex(s, mode="rgb"):
    """#RRGGBB или #RRGGBBAA -> [r,g,b,a] 0..1."""
    s = str(s).lstrip("#")
    if len(s) == 6:
        s += "FF"
    if len(s) != 8:
        raise ValueError("bad color " + s)
    return [int(s[i:i + 2], 16) / 255.0 for i in (0, 2, 4, 6)]


def get_hex_from_color(c):
    """[r,g,b,a] -> #RRGGBB."""
    return "#%02X%02X%02X" % tuple(int(round(v * 255)) for v in c[:3])

APP_NAME = "Animate Studio"
APP_VERSION = "1.0"

# ---------------------------------------------------------------------------
# Цветовая тема (тёмная, профессиональная)
# ---------------------------------------------------------------------------

THEME = {
    "bg": (0.055, 0.07, 0.095, 1),
    "panel": (0.09, 0.11, 0.145, 1),
    "panel2": (0.115, 0.14, 0.18, 1),
    "border": (0.19, 0.23, 0.30, 1),
    "text": (0.86, 0.91, 0.97, 1),
    "muted": (0.52, 0.60, 0.70, 1),
    "accent": (0.30, 0.76, 1.0, 1),
    "accent2": (1.0, 0.75, 0.35, 1),
    "danger": (1.0, 0.42, 0.42, 1),
    "ok": (0.35, 0.85, 0.55, 1),
}


def hx(color):
    """[r,g,b,a] 0..1 -> #RRGGBB."""
    return get_hex_from_color(color)[:7]


# ---------------------------------------------------------------------------
# Модель проекта
# ---------------------------------------------------------------------------

def new_object(typ, points, fill, stroke, width, opacity=1.0):
    return {
        "id": uuid.uuid4().hex,
        "type": typ,
        "points": [[float(x), float(y)] for x, y in points],
        "fill": fill,
        "stroke": stroke,
        "width": float(width),
        "opacity": float(opacity),
        "scale": 1.0,
        "rotation": 0.0,
    }


def new_layer(name):
    return {"name": name, "visible": True, "opacity": 1.0, "objects": []}


def new_frame(name="Слой 1"):
    return {"layers": [new_layer(name)]}


def new_project():
    return {
        "format": "animate-studio-mobile",
        "version": 1,
        "width": 1280,
        "height": 720,
        "background": "#F2F5FA",
        "fps": 12,
        "frames": [new_frame()],
        "current_frame": 0,
        "active_layer": 0,
    }


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(ca, cb, t):
    a = get_color_from_hex(ca if ca.startswith("#") else "#" + ca)
    b = get_color_from_hex(cb if cb.startswith("#") else "#" + cb)
    return hx([lerp(a[i], b[i], t) for i in range(4)])


def object_centroid(obj):
    pts = obj["points"]
    if not pts:
        return 0.0, 0.0
    sx = sum(p[0] for p in pts) / len(pts)
    sy = sum(p[1] for p in pts) / len(pts)
    return sx, sy


def transformed_points(obj):
    """Точки объекта с учётом поворота и масштаба вокруг центра."""
    cx, cy = object_centroid(obj)
    ang = math.radians(obj.get("rotation", 0.0))
    sc = obj.get("scale", 1.0)
    ca, sa = math.cos(ang), math.sin(ang)
    out = []
    for x, y in obj["points"]:
        dx, dy = (x - cx) * sc, (y - cy) * sc
        out.append([cx + dx * ca - dy * sa, cy + dx * sa + dy * ca])
    return out


def object_bbox(obj):
    pts = transformed_points(obj)
    if not pts:
        return [0, 0, 0, 0]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    pad = obj.get("width", 2.0) + 4.0
    return [min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad]


def hit_object(obj, x, y, tol=8.0):
    x0, y0, x1, y1 = object_bbox(obj)
    return (x0 - tol) <= x <= (x1 + tol) and (y0 - tol) <= y <= (y1 + tol)


def normalize_project(raw):
    p = new_project()
    if not isinstance(raw, dict):
        return p
    p["width"] = int(raw.get("width", 1280))
    p["height"] = int(raw.get("height", 720))
    p["background"] = str(raw.get("background", "#F2F5FA"))
    p["fps"] = max(1, min(60, int(raw.get("fps", 12))))
    frames = []
    for f in raw.get("frames", []) or []:
        layers = []
        for l in f.get("layers", []) or []:
            objs = []
            for o in l.get("objects", []) or []:
                pts = o.get("points") or [[0, 0], [10, 10]]
                objs.append({
                    "id": str(o.get("id", uuid.uuid4().hex)),
                    "type": str(o.get("type", "stroke")),
                    "points": [[float(x), float(y)] for x, y in pts],
                    "fill": str(o.get("fill", "#00000000")),
                    "stroke": str(o.get("stroke", "#000000")),
                    "width": float(o.get("width", 3.0)),
                    "opacity": float(o.get("opacity", 1.0)),
                    "scale": float(o.get("scale", 1.0)),
                    "rotation": float(o.get("rotation", 0.0)),
                })
            layers.append({
                "name": str(l.get("name", "Слой")),
                "visible": bool(l.get("visible", True)),
                "opacity": float(l.get("opacity", 1.0)),
                "objects": objs,
            })
        if not layers:
            layers = [new_layer("Слой 1")]
        frames.append({"layers": layers})
    if not frames:
        frames = [new_frame()]
    p["frames"] = frames
    p["current_frame"] = max(0, min(len(frames) - 1, int(raw.get("current_frame", 0))))
    p["active_layer"] = 0
    return p


# ---------------------------------------------------------------------------
# Отрисовка объектов (Kivy)
# ---------------------------------------------------------------------------

def draw_object_kivy(graphics_canvas, obj, tint=None, alpha_scale=1.0):
    """Добавляет графические инструкции объекта на canvas."""
    pts = transformed_points(obj)
    if len(pts) < 2:
        return
    opacity = max(0.0, min(1.0, obj.get("opacity", 1.0) * alpha_scale))
    stroke = tint or obj.get("stroke", "#333333")
    fill = obj.get("fill", "#00000000")
    width = max(0.5, obj.get("width", 2.0))

    flat = []
    for x, y in pts:
        flat.extend([x, y])

    with graphics_canvas:
        PushMatrix()
        # заливка/обводка
        stroke_c = get_color_from_hex(stroke if stroke.startswith("#") else "#" + stroke)
        fill_c = get_color_from_hex(fill if len(fill) >= 7 else "#00000000")
        typ = obj.get("type", "stroke")

        if tint is not None:
            # режим кальки: только контур
            Color(stroke_c[0], stroke_c[1], stroke_c[2], opacity)
            Line(points=flat, width=1.5, close=(typ in ("rect", "ellipse", "polygon")))
        else:
            if fill_c[3] > 0.01 and typ != "line":
                Color(fill_c[0], fill_c[1], fill_c[2], fill_c[3] * opacity)
                if typ == "rect":
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    Rectangle(pos=(min(xs), min(ys)), size=(max(xs) - min(xs), max(ys) - min(ys)))
                elif typ == "ellipse":
                    xs = [p[0] for p in pts]
                    ys = [p[1] for p in pts]
                    KEllipse(pos=(min(xs), min(ys)), size=(max(xs) - min(xs), max(ys) - min(ys)))
                else:
                    Line(points=flat, close=True)
            if stroke_c[3] > 0.01 and width > 0:
                Color(stroke_c[0], stroke_c[1], stroke_c[2], stroke_c[3] * opacity)
                Line(points=flat, width=width, close=(typ in ("rect", "ellipse", "polygon")))
        PopMatrix()


def draw_object_pil(draw, obj):
    """Отрисовка объекта в PIL ImageDraw (экспорт)."""
    pts = transformed_points(obj)
    if len(pts) < 2:
        return
    typ = obj.get("type", "stroke")
    stroke = obj.get("stroke", "#333333")
    fill = obj.get("fill", "#00000000")
    width = max(1, int(round(obj.get("width", 2.0))))
    s_c = tuple(int(v * 255) for v in get_color_from_hex(stroke if stroke.startswith("#") else "#" + stroke))
    f_h = fill if len(fill) >= 7 else "#00000000"
    f_c = tuple(int(v * 255) for v in get_color_from_hex(f_h))

    if typ == "ellipse":
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        bbox = [min(xs), min(ys), max(xs), max(ys)]
        draw.ellipse(bbox, fill=(f_c if f_c[3] > 0 else None), outline=(s_c if s_c[3] > 0 else None), width=width)
    elif typ == "rect":
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        bbox = [min(xs), min(ys), max(xs), max(ys)]
        draw.rectangle(bbox, fill=(f_c if f_c[3] > 0 else None), outline=(s_c if s_c[3] > 0 else None), width=width)
    else:
        flat = [tuple(p) for p in pts]
        if f_c[3] > 0 and typ != "line":
            draw.polygon(flat, fill=f_c)
        draw.line(flat, fill=s_c, width=width, joint="curve")


# ---------------------------------------------------------------------------
# Виджет холста
# ---------------------------------------------------------------------------

class DrawingCanvas(Widget):
    project = ObjectProperty(None)

    def __init__(self, app_ref, **kwargs):
        super().__init__(**kwargs)
        self.app_ref = app_ref
        self.temp_obj = None
        self.drag_start = None
        self.drag_ids = None
        self.bind(size=self.redraw, pos=self.redraw)

    # --- отображение ---
    def view(self):
        """Масштаб и смещение проекта в виджете."""
        p = self.project or new_project()
        pw, ph = max(1, p["width"]), max(1, p["height"])
        s = min(self.width / pw, self.height / ph) if pw and ph else 1.0
        ox = self.x + (self.width - pw * s) / 2
        oy = self.y + (self.height - ph * s) / 2
        return s, ox, oy

    def to_project(self, x, y):
        s, ox, oy = self.view()
        return (x - ox) / s, (y - oy) / s

    def redraw(self, *args):
        self.canvas.clear()
        p = self.project
        if p is None:
            return
        s, ox, oy = self.view()
        pw, ph = p["width"], p["height"]
        with self.canvas:
            # рабочая область
            Color(0.16, 0.18, 0.22, 1)
            Rectangle(pos=(ox - 4, oy - 4), size=(pw * s + 8, ph * s + 8))
            bg = get_color_from_hex(p["background"])
            Color(*bg)
            Rectangle(pos=(ox, oy), size=(pw * s, ph * s))

            # сетка
            Color(0, 0, 0, 0.08)
            step = 64
            x = 0
            while x <= pw:
                Line(points=[ox + x * s, oy, ox + x * s, oy + ph * s], width=1)
                x += step
            y = 0
            while y <= ph:
                Line(points=[ox, oy + y * s, ox + pw * s, oy + y * s], width=1)
                y += step

            PushMatrix()
            Translate(ox, oy)
            Scale(s, s, 1)

            idx = p["current_frame"]
            frames = p["frames"]
            onion = self.app_ref.onion_enabled
            if onion and idx > 0:
                prev = frames[idx - 1]
                for layer in prev.get("layers", []):
                    if layer.get("visible", True):
                        for o in layer.get("objects", []):
                            draw_object_kivy(self.canvas, o, tint="#E25555", alpha_scale=0.35)
            if onion and idx + 1 < len(frames):
                nxt = frames[idx + 1]
                for layer in nxt.get("layers", []):
                    if layer.get("visible", True):
                        for o in layer.get("objects", []):
                            draw_object_kivy(self.canvas, o, tint="#4CC2FF", alpha_scale=0.35)

            frame = frames[idx]
            for li, layer in enumerate(frame.get("layers", [])):
                if not layer.get("visible", True):
                    continue
                for o in layer.get("objects", []):
                    draw_object_kivy(self.canvas, o, alpha_scale=layer.get("opacity", 1.0))

            if self.temp_obj is not None:
                draw_object_kivy(self.canvas, self.temp_obj)

            # рамка выделения
            for o in self.app_ref.selected_objects():
                x0, y0, x1, y1 = object_bbox(o)
                Color(*THEME["accent"])
                Line(rectangle=(x0, y0, x1 - x0, y1 - y0), width=1.5)
            PopMatrix()

    # --- касания ---
    def on_touch_down(self, touch):
        if not self.collide_point(*touch.pos):
            return super().on_touch_down(touch)
        touch.grab(self)
        x, y = self.to_project(*touch.pos)
        tool = self.app_ref.tool
        self.drag_start = (x, y)
        if tool == "brush":
            self.temp_obj = new_object("stroke", [(x, y), (x + 0.1, y + 0.1)],
                                       "#00000000", self.app_ref.stroke_color,
                                       self.app_ref.stroke_width, self.app_ref.obj_opacity)
        elif tool == "eraser":
            self._erase_at(x, y)
        elif tool in ("rect", "ellipse", "line"):
            self.temp_obj = new_object(tool, [(x, y), (x + 0.1, y + 0.1)],
                                       self.app_ref.fill_color if tool != "line" else "#00000000",
                                       self.app_ref.stroke_color,
                                       self.app_ref.stroke_width, self.app_ref.obj_opacity)
        elif tool == "fill":
            self._fill_at(x, y)
        elif tool == "select":
            self.app_ref.select_at(x, y)
            self.drag_ids = [o["id"] for o in self.app_ref.selected_objects()]
        self.redraw()
        return True

    def on_touch_move(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_move(touch)
        x, y = self.to_project(*touch.pos)
        tool = self.app_ref.tool
        if tool == "brush" and self.temp_obj is not None:
            self.temp_obj["points"].append([x, y])
        elif tool == "eraser":
            self._erase_at(x, y)
        elif tool in ("rect", "ellipse", "line") and self.temp_obj is not None:
            sx, sy = self.drag_start
            if self.app_ref.snap_shapes and tool != "line":
                d = max(abs(x - sx), abs(y - sy))
                x = sx + d * (1 if x >= sx else -1)
                y = sy + d * (1 if y >= sy else -1)
            self.temp_obj["points"] = [[sx, sy], [x, y]]
        elif tool == "select" and self.drag_start is not None and self.drag_ids:
            dx = x - self.drag_start[0]
            dy = y - self.drag_start[1]
            for o in self.app_ref.selected_objects():
                for pt in o["points"]:
                    pt[0] += dx
                    pt[1] += dy
            self.drag_start = (x, y)
            self.app_ref.mark_dirty()
        self.redraw()
        return True

    def on_touch_up(self, touch):
        if touch.grab_current is not self:
            return super().on_touch_up(touch)
        touch.ungrab(self)
        if self.temp_obj is not None:
            obj = self.temp_obj
            self.temp_obj = None
            bbox = object_bbox(obj)
            if (bbox[2] - bbox[0]) > 2 or (bbox[3] - bbox[1]) > 2 or obj["type"] == "stroke":
                self.app_ref.add_object(obj)
        self.drag_start = None
        self.drag_ids = None
        self.redraw()
        return True

    def _erase_at(self, x, y):
        frame = self.app_ref.current_frame()
        layer = self.app_ref.current_layer()
        objs = layer["objects"]
        for i in range(len(objs) - 1, -1, -1):
            if hit_object(objs[i], x, y, tol=12.0):
                del objs[i]
                self.app_ref.mark_dirty()
                return

    def _fill_at(self, x, y):
        frame = self.app_ref.current_frame()
        for layer in frame["layers"]:
            for o in reversed(layer["objects"]):
                if hit_object(o, x, y, tol=6.0):
                    o["fill"] = self.app_ref.fill_color
                    self.app_ref.mark_dirty()
                    return


# ---------------------------------------------------------------------------
# Панель инструментов и свойств
# ---------------------------------------------------------------------------

class ToolButton(ToggleButton):
    pass


class StudioPanel(BoxLayout):
    pass


# ---------------------------------------------------------------------------
# Гайд
# ---------------------------------------------------------------------------

GUIDE_TEXT = (
    "[b][size=22]Animate Studio — гайд по использованию[/size][/b]\n\n"
    "[b][color=#4cc2ff]1. Рисование[/color][/b]\n"
    "• [b]Кисть[/b] — ведите пальцем по холсту, получится мазок.\n"
    "• [b]Прямоугольник / Эллипс / Линия[/b] — зажмите палец и протяните. "
    "Кнопка «Квадрат/круг» включает правильные формы.\n"
    "• [b]Заливка[/b] — коснитесь объекта, чтобы залить его выбранным цветом.\n"
    "• [b]Ластик[/b] — касанием удалить объект.\n\n"
    "[b][color=#4cc2ff]2. Выбор цвета[/color][/b]\n"
    "• Кнопка [b]«Заливка»[/b] или [b]«Обводка»[/b] на правой панели открывает палитру — "
    "выберите цвет и нажмите «Готово».\n"
    "• [b]Толщина[/b] — ползунок «Толщина», [b]Прозрачность[/b] — ползунок «Прозрачность».\n"
    "• Кнопка «Пипетка» копирует цвет с объекта.\n\n"
    "[b][color=#4cc2ff]3. Выделение и трансформация[/color][/b]\n"
    "• Инструмент [b]«Выделение»[/b]: коснитесь объекта, чтобы выбрать, "
    "тяните пальцем, чтобы переместить.\n"
    "• Кнопки [b]−/+ угла[/b] поворачивают, [b]−/+ масштаб[/b] меняют размер. "
    "[b]Дубль[/b] — копия, [b]Удалить[/b] — стереть.\n\n"
    "[b][color=#4cc2ff]4. Слои[/color][/b]\n"
    "• Список «Слои»: кнопки [b]+[/b] — новый слой, [b]↑/↓[/b] — порядок, "
    "[b]глаз[/b] — показать/скрыть.\n"
    "• Рисование идёт в активный слой (подсвечен).\n\n"
    "[b][color=#4cc2ff]5. Таймлайн (внизу)[/color][/b]\n"
    "• Каждый квадратик — кадр. Коснитесь кадра, чтобы перейти к нему.\n"
    "• [b]+ Кадр[/b] — копия текущего (ключевой кадр), [b]+ Пустой[/b] — пустой кадр.\n"
    "• [b]Tween[/b] — авто-интерполяция движения и трансформации объектов "
    "от текущего кадра к следующему.\n"
    "• [b]Калька[/b] — полупрозрачные контуры предыдущего (красный) и "
    "следующего (синий) кадров.\n"
    "• [b]FPS[/b] — скорость анимации, [b]▶[/b] — воспроизведение.\n\n"
    "[b][color=#4cc2ff]6. Проекты и экспорт[/color][/b]\n"
    "• [b]Сохранить[/b] — проект в JSON (можно открыть позже через «Открыть»).\n"
    "• [b]GIF[/b] — анимированная картинка, [b]PNG[/b] — каждый кадр отдельным файлом.\n"
    "Файлы сохраняются в папку приложения (на Android — в память устройства).\n\n"
    "[b][color=#4cc2ff]7. Полезное[/color][/b]\n"
    "• [b]Отмена / Повтор[/b] — кнопки ↩/↪ на верхней панели.\n"
    "• Все действия мгновенно попадают в текущий кадр и слой.\n"
)


# ---------------------------------------------------------------------------
# Приложение
# ---------------------------------------------------------------------------

class AnimateStudioApp(App):
    title = APP_NAME
    icon = "icon.png"

    tool = StringProperty("brush")
    fill_color = StringProperty("#4CC2FF")
    stroke_color = StringProperty("#EAF3FF")
    stroke_width = NumericProperty(4.0)
    obj_opacity = NumericProperty(1.0)
    onion_enabled = True
    snap_shapes = True
    playing = False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.project = new_project()
        self.selection = []            # list of object ids
        self.undo_stack = []
        self.redo_stack = []
        self.play_ev = None
        self._file_name = "project"

    # --- доступ к модели ---
    def current_frame(self):
        return self.project["frames"][self.project["current_frame"]]

    def current_layer(self):
        fr = self.current_frame()
        li = min(self.project["active_layer"], len(fr["layers"]) - 1)
        return fr["layers"][li]

    def selected_objects(self):
        out = []
        for layer in self.current_frame()["layers"]:
            for o in layer["objects"]:
                if o["id"] in self.selection:
                    out.append(o)
        return out

    def select_at(self, x, y):
        self.selection = []
        for layer in reversed(self.current_frame()["layers"]):
            if not layer.get("visible", True):
                continue
            for o in reversed(layer["objects"]):
                if hit_object(o, x, y):
                    self.selection = [o["id"]]
                    self.update_status("Объект выбран")
                    return
        self.update_status("Выделение снято")

    # --- история ---
    def snapshot(self):
        self.undo_stack.append(json.dumps(self.project, ensure_ascii=False))
        if len(self.undo_stack) > 40:
            self.undo_stack.pop(0)
        self.redo_stack.clear()

    def mark_dirty(self):
        pass  # объекты мутируются на месте; снимок делается до действия

    def undo(self):
        if not self.undo_stack:
            self.update_status("Нечего отменять")
            return
        self.redo_stack.append(json.dumps(self.project, ensure_ascii=False))
        self.project = normalize_project(json.loads(self.undo_stack.pop()))
        self.selection = []
        self.refresh_all()

    def redo(self):
        if not self.redo_stack:
            self.update_status("Нечего повторять")
            return
        self.undo_stack.append(json.dumps(self.project, ensure_ascii=False))
        self.project = normalize_project(json.loads(self.redo_stack.pop()))
        self.selection = []
        self.refresh_all()

    # --- действия ---
    def add_object(self, obj):
        self.snapshot()
        self.current_layer()["objects"].append(obj)
        self.refresh_all()

    def delete_selected(self):
        if not self.selection:
            self.update_status("Ничего не выбрано")
            return
        self.snapshot()
        ids = set(self.selection)
        for layer in self.current_frame()["layers"]:
            layer["objects"] = [o for o in layer["objects"] if o["id"] not in ids]
        self.selection = []
        self.refresh_all()
        self.update_status("Удалено")

    def duplicate_selected(self):
        sel = self.selected_objects()
        if not sel:
            self.update_status("Ничего не выбрано")
            return
        self.snapshot()
        layer = self.current_layer()
        for o in sel:
            c = json.loads(json.dumps(o))
            c["id"] = uuid.uuid4().hex
            for pt in c["points"]:
                pt[0] += 24
                pt[1] += 24
            layer["objects"].append(c)
            self.selection = [c["id"]]
        self.refresh_all()
        self.update_status("Скопировано")

    def transform_selected(self, d_rot=0.0, d_scale=0.0):
        sel = self.selected_objects()
        if not sel:
            self.update_status("Ничего не выбрано")
            return
        self.snapshot()
        for o in sel:
            o["rotation"] = (o.get("rotation", 0.0) + d_rot) % 360.0
            o["scale"] = max(0.1, min(10.0, o.get("scale", 1.0) + d_scale))
        self.refresh_all()

    def set_selected_fill(self, color):
        sel = self.selected_objects()
        if not sel:
            return
        self.snapshot()
        for o in sel:
            o["fill"] = color
        self.refresh_all()

    def set_selected_stroke(self, color):
        sel = self.selected_objects()
        if not sel:
            return
        self.snapshot()
        for o in sel:
            o["stroke"] = color
        self.refresh_all()

    # --- слои ---
    def layer_add(self):
        self.snapshot()
        for fr in self.project["frames"]:
            fr["layers"].append(new_layer("Слой %d" % (len(fr["layers"]) + 1)))
        self.project["active_layer"] = len(self.current_frame()["layers"]) - 1
        self.refresh_all()

    def layer_delete(self):
        fr = self.current_frame()
        if len(fr["layers"]) <= 1:
            self.update_status("Нельзя удалить последний слой")
            return
        self.snapshot()
        li = self.project["active_layer"]
        for f in self.project["frames"]:
            if len(f["layers"]) > li:
                del f["layers"][li]
        self.project["active_layer"] = max(0, li - 1)
        self.refresh_all()

    def layer_move(self, direction):
        fr = self.current_frame()
        li = self.project["active_layer"]
        lj = li + direction
        if lj < 0 or lj >= len(fr["layers"]):
            return
        self.snapshot()
        for f in self.project["frames"]:
            f["layers"][li], f["layers"][lj] = f["layers"][lj], f["layers"][li]
        self.project["active_layer"] = lj
        self.refresh_all()

    def layer_toggle_visible(self):
        self.snapshot()
        self.current_layer()["visible"] = not self.current_layer().get("visible", True)
        self.refresh_all()

    # --- кадры ---
    def frame_select(self, idx):
        self.project["current_frame"] = max(0, min(len(self.project["frames"]) - 1, idx))
        self.selection = []
        self.refresh_all()

    def frame_add_key(self):
        self.snapshot()
        cur = self.project["current_frame"]
        src = json.loads(json.dumps(self.current_frame()))
        for layer in src["layers"]:
            for o in layer["objects"]:
                o["id"] = uuid.uuid4().hex
        self.project["frames"].insert(cur + 1, src)
        self.project["current_frame"] = cur + 1
        self.refresh_all()
        self.update_status("Ключевой кадр добавлен")

    def frame_add_empty(self):
        self.snapshot()
        cur = self.project["current_frame"]
        n = len(self.current_frame()["layers"])
        fr = {"layers": [new_layer("Слой %d" % (i + 1)) for i in range(n)]}
        self.project["frames"].insert(cur + 1, fr)
        self.project["current_frame"] = cur + 1
        self.refresh_all()
        self.update_status("Пустой кадр добавлен")

    def frame_delete(self):
        if len(self.project["frames"]) <= 1:
            self.update_status("Нельзя удалить последний кадр")
            return
        self.snapshot()
        cur = self.project["current_frame"]
        del self.project["frames"][cur]
        self.project["current_frame"] = min(cur, len(self.project["frames"]) - 1)
        self.refresh_all()

    def frame_tween(self):
        """Авто-интерполяция движения/трансформации к текущему кадру от предыдущего."""
        cur = self.project["current_frame"]
        if cur == 0:
            self.update_status("Tween: нужен предыдущий кадр")
            return
        self.snapshot()
        prev = self.project["frames"][cur - 1]
        frame = self.project["frames"][cur]
        n_in = 5  # количество промежуточных кадров
        new_frames = []
        for k in range(1, n_in + 1):
            t = k / (n_in + 1.0)
            nf = {"layers": []}
            for li, layer in enumerate(frame["layers"]):
                pl = prev["layers"][li] if li < len(prev["layers"]) else {"objects": []}
                by_id = {o["id"]: o for o in pl["objects"]}
                nlayer = new_layer(layer["name"])
                nlayer["visible"] = layer.get("visible", True)
                nlayer["opacity"] = lerp(pl.get("opacity", 1.0), layer.get("opacity", 1.0), t)
                for o in layer["objects"]:
                    src = by_id.get(o["id"])
                    if src is None:
                        continue  # новый объект — просто ждём конца
                    nobj = {
                        "id": uuid.uuid4().hex,
                        "type": o["type"],
                        "points": [[lerp(src["points"][i][0], o["points"][i][0], t),
                                    lerp(src["points"][i][1], o["points"][i][1], t)]
                                   for i in range(min(len(src["points"]), len(o["points"])))],
                        "fill": lerp_color(src["fill"], o["fill"], t),
                        "stroke": lerp_color(src["stroke"], o["stroke"], t),
                        "width": lerp(src["width"], o["width"], t),
                        "opacity": lerp(src["opacity"], o["opacity"], t),
                        "scale": lerp(src.get("scale", 1.0), o.get("scale", 1.0), t),
                        "rotation": lerp(src.get("rotation", 0.0), o.get("rotation", 0.0), t),
                    }
                    nlayer["objects"].append(nobj)
                nf["layers"].append(nlayer)
            new_frames.append(nf)
        self.project["frames"][cur:cur] = new_frames
        self.project["current_frame"] = cur + n_in
        self.refresh_all()
        self.update_status("Tween добавлен: %d промежуточных кадров" % n_in)

    # --- воспроизведение ---
    def toggle_play(self):
        if self.playing:
            self.stop_play()
        else:
            self.playing = True
            self.play_btn.text = "■"
            fps = max(1, self.project["fps"])
            self.play_ev = Clock.schedule_interval(self._play_tick, 1.0 / fps)

    def stop_play(self):
        self.playing = False
        self.play_btn.text = "▶"
        if self.play_ev is not None:
            self.play_ev.cancel()
            self.play_ev = None

    def _play_tick(self, dt):
        nxt = (self.project["current_frame"] + 1) % len(self.project["frames"])
        self.frame_select(nxt)

    # --- цвета ---
    def pick_color(self, which):
        current = self.fill_color if which == "fill" else self.stroke_color
        picker = ColorPicker(color=get_color_from_hex(current))
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        box.add_widget(picker)
        row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        btn_ok = Button(text="Готово", background_normal="", background_color=THEME["accent"], color=(0.05, 0.08, 0.12, 1))
        btn_cancel = Button(text="Отмена", background_normal="", background_color=THEME["panel2"], color=THEME["text"])
        row.add_widget(btn_cancel)
        row.add_widget(btn_ok)
        box.add_widget(row)
        popup = Popup(title="Цвет заливки" if which == "fill" else "Цвет обводки",
                      content=box, size_hint=(0.85, 0.85), background_color=THEME["panel"])
        def accept(*a):
            color = hx(picker.color)
            if which == "fill":
                self.fill_color = color
                self.fill_btn.background_color = get_color_from_hex(color)
                self.set_selected_fill(color)
            else:
                self.stroke_color = color
                self.stroke_btn.background_color = get_color_from_hex(color)
                self.set_selected_stroke(color)
            popup.dismiss()
        btn_ok.bind(on_release=accept)
        btn_cancel.bind(on_release=lambda *a: popup.dismiss())
        popup.open()

    # --- файлы ---
    def data_dir(self):
        if platform == "android":
            d = os.path.join(self.user_data_dir, "AnimateStudio")
        else:
            d = os.path.join(os.path.expanduser("~"), "AnimateStudio")
        os.makedirs(d, exist_ok=True)
        return d

    def save_project(self):
        self.snapshot()
        name = (self.name_input.text or "project").strip().replace(" ", "_") or "project"
        self._file_name = name
        path = os.path.join(self.data_dir(), name + ".json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.project, fh, ensure_ascii=False)
        self.update_status("Сохранено: %s" % path)
        self._toast("Сохранено", "Проект записан в:\n" + path)

    def open_project(self):
        d = self.data_dir()
        files = sorted(f for f in os.listdir(d) if f.endswith(".json"))
        if not files:
            self._toast("Открыть", "Сохранённых проектов пока нет.\nСначала нажмите «Сохранить».")
            return
        box = BoxLayout(orientation="vertical", spacing=dp(6), padding=dp(8))
        scroll = ScrollView()
        grid = GridLayout(cols=1, spacing=dp(6), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        popup = Popup(title="Открыть проект", content=box, size_hint=(0.8, 0.8), background_color=THEME["panel"])

        def make_loader(fname):
            def loader(*a):
                try:
                    with open(os.path.join(d, fname), "r", encoding="utf-8") as fh:
                        self.project = normalize_project(json.load(fh))
                    self.selection = []
                    self.refresh_all()
                    self.update_status("Открыт: " + fname)
                except Exception as exc:
                    self._toast("Ошибка", str(exc))
                popup.dismiss()
            return loader

        for fname in files:
            b = Button(text=fname, size_hint_y=None, height=dp(48), background_normal="",
                       background_color=THEME["panel2"], color=THEME["text"])
            b.bind(on_release=make_loader(fname))
            grid.add_widget(b)
        scroll.add_widget(grid)
        box.add_widget(scroll)
        close = Button(text="Закрыть", size_hint_y=None, height=dp(44), background_normal="",
                       background_color=THEME["panel2"], color=THEME["text"])
        close.bind(on_release=lambda *a: popup.dismiss())
        box.add_widget(close)
        popup.open()

    def _render_frame_pil(self, idx):
        from PIL import Image, ImageDraw
        p = self.project
        img = Image.new("RGBA", (p["width"], p["height"]),
                        tuple(int(v * 255) for v in get_color_from_hex(p["background"])))
        frame = p["frames"][idx]
        for layer in frame["layers"]:
            if not layer.get("visible", True):
                continue
            layer_img = Image.new("RGBA", img.size, (0, 0, 0, 0))
            draw = ImageDraw.Draw(layer_img)
            for o in layer["objects"]:
                draw_object_pil(draw, o)
            if layer.get("opacity", 1.0) < 1.0:
                alpha = layer_img.getchannel("A").point(lambda a: int(a * layer["opacity"]))
                layer_img.putalpha(alpha)
            img = Image.alpha_composite(img, layer_img)
        return img.convert("RGB")

    def export_gif(self):
        try:
            from PIL import Image
        except ImportError:
            self._toast("Ошибка", "Pillow не установлен")
            return
        self._toast("Экспорт GIF", "Подготовка кадров...")
        name = (self.name_input.text or "animation").strip().replace(" ", "_") or "animation"
        path = os.path.join(self.data_dir(), name + ".gif")
        frames = [self._render_frame_pil(i) for i in range(len(self.project["frames"]))]
        dur = int(1000 / max(1, self.project["fps"]))
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=dur, loop=0)
        self.update_status("GIF: " + path)
        self._toast("GIF готов", "Файл сохранён:\n" + path)

    def export_png(self):
        self._toast("Экспорт PNG", "Подготовка кадров...")
        name = (self.name_input.text or "frame").strip().replace(" ", "_") or "frame"
        d = os.path.join(self.data_dir(), name + "_png")
        os.makedirs(d, exist_ok=True)
        for i in range(len(self.project["frames"])):
            img = self._render_frame_pil(i)
            img.save(os.path.join(d, "%s_%03d.png" % (name, i + 1)))
        self.update_status("PNG: " + d)
        self._toast("PNG готовы", "Кадры сохранены в:\n" + d)

    # --- UI helpers ---
    def _toast(self, title, text):
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        lab = Label(text=text, color=THEME["text"], halign="left", valign="middle")
        lab.bind(size=lab.setter("text_size"))
        box.add_widget(lab)
        btn = Button(text="OK", size_hint_y=None, height=dp(46), background_normal="",
                     background_color=THEME["accent"], color=(0.05, 0.08, 0.12, 1))
        popup = Popup(title=title, content=box, size_hint=(0.75, 0.5), background_color=THEME["panel"])
        btn.bind(on_release=lambda *a: popup.dismiss())
        box.add_widget(btn)
        popup.open()

    def show_guide(self):
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        scroll = ScrollView()
        lab = Label(text=GUIDE_TEXT, markup=True, size_hint_y=None, color=THEME["text"],
                    halign="left", valign="top")
        lab.bind(width=lambda w, v: setattr(lab, "text_size", (v, None)))
        lab.bind(texture_size=lambda w, v: setattr(lab, "height", v[1] + dp(40)))
        scroll.add_widget(lab)
        box.add_widget(scroll)
        btn = Button(text="Закрыть", size_hint_y=None, height=dp(46), background_normal="",
                     background_color=THEME["accent"], color=(0.05, 0.08, 0.12, 1))
        popup = Popup(title="Гайд по использованию", content=box, size_hint=(0.9, 0.9),
                      background_color=THEME["panel"])
        btn.bind(on_release=lambda *a: popup.dismiss())
        box.add_widget(btn)
        popup.open()

    def set_tool(self, tool):
        self.tool = tool
        self.update_status("Инструмент: " + tool)

    def update_status(self, text):
        if hasattr(self, "status_label"):
            self.status_label.text = text

    def refresh_all(self):
        if hasattr(self, "canvas_widget"):
            self.canvas_widget.project = self.project
            self.canvas_widget.redraw()
        if hasattr(self, "frame_bar"):
            self.rebuild_frame_bar()
        if hasattr(self, "layer_list"):
            self.rebuild_layer_list()

    # --- построение интерфейса ---
    def build(self):
        try:
            return self._build_ui()
        except Exception:
            text = traceback.format_exc()
            _write_crash_log(text)
            box = BoxLayout(orientation="vertical", padding=dp(16))
            box.add_widget(Label(
                text="Ошибка запуска Animate Studio:\n\n" + text,
                color=(1, 0.5, 0.4, 1), font_size="13sp",
                halign="left", valign="top"))
            box.bind(size=lambda w, s: setattr(box.children[0], "text_size", s))
            return box

    def _build_ui(self):
        if Window is not None:
            Window.clearcolor = THEME["bg"]
        root = BoxLayout(orientation="vertical", padding=dp(6), spacing=dp(6))

        # ===== верхняя панель =====
        top = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
        def tool_btn(text, tool, group="tools"):
            b = ToggleButton(text=text, group=group, background_normal="",
                             background_color=THEME["panel2"], color=THEME["text"],
                             size_hint_x=None, width=dp(92))
            b.bind(on_release=lambda *a: self.set_tool(tool))
            return b
        self.btn_select = tool_btn("Выделение", "select")
        self.btn_brush = tool_btn("Кисть", "brush")
        self.btn_brush.state = "down"
        self.btn_rect = tool_btn("Прямоуг.", "rect")
        self.btn_ellipse = tool_btn("Эллипс", "ellipse")
        self.btn_line = tool_btn("Линия", "line")
        self.btn_fill = tool_btn("Заливка", "fill")
        self.btn_eraser = tool_btn("Ластик", "eraser")
        for b in (self.btn_select, self.btn_brush, self.btn_rect, self.btn_ellipse,
                  self.btn_line, self.btn_fill, self.btn_eraser):
            top.add_widget(b)

        def act_btn(text, cb, color=None, width=dp(64)):
            b = Button(text=text, background_normal="",
                       background_color=color or THEME["panel2"], color=THEME["text"],
                       size_hint_x=None, width=width)
            b.bind(on_release=lambda *a: cb())
            return b
        top.add_widget(act_btn("↩", self.undo, width=dp(52)))
        top.add_widget(act_btn("↪", self.redo, width=dp(52)))
        self.name_input = TextInput(
            text="project", hint_text="имя файла", multiline=False,
            size_hint_x=None, width=dp(160), background_color=THEME["panel2"],
            foreground_color=THEME["text"], cursor_color=THEME["accent"], padding=[dp(8), dp(14)])
        top.add_widget(self.name_input)
        top.add_widget(act_btn("Сохранить", self.save_project, color=THEME["accent"]))
        top.add_widget(act_btn("Открыть", self.open_project))
        top.add_widget(act_btn("Гайд", self.show_guide, color=THEME["accent2"]))
        root.add_widget(top)

        # ===== средняя часть =====
        mid = BoxLayout(spacing=dp(6))
        self.canvas_widget = DrawingCanvas(self)
        self.canvas_widget.project = self.project
        mid.add_widget(self.canvas_widget)

        # правая панель свойств
        side = BoxLayout(orientation="vertical", size_hint_x=None, width=dp(216),
                         spacing=dp(6), padding=dp(6))
        with side.canvas.before:
            _C = Color
            _R = Rectangle
            _C(*THEME["panel"])
            _rect = _R(pos=side.pos, size=side.size)

        def _fix_rect(*a):
            _rect.pos = side.pos
            _rect.size = side.size

        side.bind(pos=_fix_rect, size=_fix_rect)

        def section(title):
            lab = Label(text=title, size_hint_y=None, height=dp(26), color=THEME["muted"],
                        font_size="12sp", halign="left")
            lab.bind(size=lab.setter("text_size"))
            side.add_widget(lab)

        section("ЦВЕТ")
        color_row = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        self.fill_btn = Button(text="Заливка", background_normal="",
                               background_color=get_color_from_hex(self.fill_color),
                               color=(0.05, 0.08, 0.12, 1), bold=True)
        self.fill_btn.bind(on_release=lambda *a: self.pick_color("fill"))
        self.stroke_btn = Button(text="Обводка", background_normal="",
                                 background_color=get_color_from_hex(self.stroke_color),
                                 color=(0.05, 0.08, 0.12, 1), bold=True)
        self.stroke_btn.bind(on_release=lambda *a: self.pick_color("stroke"))
        color_row.add_widget(self.fill_btn)
        color_row.add_widget(self.stroke_btn)
        side.add_widget(color_row)

        section("ТОЛЩИНА")
        self.width_slider = Slider(min=1, max=48, value=self.stroke_width, size_hint_y=None, height=dp(32))
        self.width_lab = Label(text="%.0f px" % self.stroke_width, size_hint_y=None, height=dp(20), color=THEME["muted"])
        def on_width(inst, val):
            self.stroke_width = val
            self.width_lab.text = "%.0f px" % val
        self.width_slider.bind(value=on_width)
        side.add_widget(self.width_slider)
        side.add_widget(self.width_lab)

        section("ПРОЗРАЧНОСТЬ")
        self.op_slider = Slider(min=0.05, max=1.0, value=1.0, size_hint_y=None, height=dp(32))
        self.op_lab = Label(text="100%", size_hint_y=None, height=dp(20), color=THEME["muted"])
        def on_op(inst, val):
            self.obj_opacity = val
            self.op_lab.text = "%d%%" % int(val * 100)
            for o in self.selected_objects():
                o["opacity"] = val
            self.canvas_widget.redraw()
        self.op_slider.bind(value=on_op)
        side.add_widget(self.op_slider)
        side.add_widget(self.op_lab)

        section("ОБЪЕКТ")
        obj_row1 = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        obj_row2 = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        obj_row1.add_widget(act_btn("−15°", lambda: self.transform_selected(d_rot=-15)))
        obj_row1.add_widget(act_btn("+15°", lambda: self.transform_selected(d_rot=15)))
        obj_row1.add_widget(act_btn("− масш", lambda: self.transform_selected(d_scale=-0.1)))
        obj_row1.add_widget(act_btn("+ масш", lambda: self.transform_selected(d_scale=0.1)))
        obj_row2.add_widget(act_btn("Дубль", self.duplicate_selected))
        obj_row2.add_widget(act_btn("Удалить", self.delete_selected, color=THEME["danger"]))
        side.add_widget(obj_row1)
        side.add_widget(obj_row2)

        section("СЛОИ")
        self.layer_list = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        self.layer_list.bind(minimum_height=self.layer_list.setter("height"))
        layers_scroll = ScrollView(size_hint_y=0.35)
        layers_scroll.add_widget(self.layer_list)
        side.add_widget(layers_scroll)
        lay_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        lay_row.add_widget(act_btn("+", self.layer_add, width=dp(44)))
        lay_row.add_widget(act_btn("−", self.layer_delete, width=dp(44)))
        lay_row.add_widget(act_btn("↑", lambda: self.layer_move(1), width=dp(44)))
        lay_row.add_widget(act_btn("↓", lambda: self.layer_move(-1), width=dp(44)))
        lay_row.add_widget(act_btn("◉", self.layer_toggle_visible, width=dp(44)))
        side.add_widget(lay_row)

        section("ФОРМА / КАЛЬКА")
        fx_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.snap_btn = ToggleButton(text="Квадрат/круг", state="down", background_normal="",
                                     background_color=THEME["panel2"], color=THEME["text"])
        self.snap_btn.bind(on_release=lambda *a: setattr(self, "snap_shapes", self.snap_btn.state == "down"))
        self.onion_btn = ToggleButton(text="Калька", background_normal="",
                                      background_color=THEME["panel2"], color=THEME["text"])
        self.onion_btn.bind(on_release=lambda *a: setattr(self, "onion_enabled", self.onion_btn.state == "down"))
        fx_row.add_widget(self.snap_btn)
        fx_row.add_widget(self.onion_btn)
        side.add_widget(fx_row)

        section("ЭКСПОРТ")
        exp_row = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        exp_row.add_widget(act_btn("GIF", self.export_gif, color=THEME["ok"]))
        exp_row.add_widget(act_btn("PNG", self.export_png, color=THEME["ok"]))
        side.add_widget(exp_row)
        side.add_widget(Label(size_hint_y=1))
        mid.add_widget(side)
        root.add_widget(mid)

        # ===== таймлайн =====
        tl = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(116), spacing=dp(4))
        tl_controls = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(6))
        self.play_btn = Button(text="▶", size_hint_x=None, width=dp(52), background_normal="",
                               background_color=THEME["accent"], color=(0.05, 0.08, 0.12, 1), bold=True)
        self.play_btn.bind(on_release=lambda *a: self.toggle_play())
        tl_controls.add_widget(self.play_btn)
        tl_controls.add_widget(act_btn("+ Кадр", self.frame_add_key))
        tl_controls.add_widget(act_btn("+ Пустой", self.frame_add_empty))
        tl_controls.add_widget(act_btn("− Кадр", self.frame_delete))
        tl_controls.add_widget(act_btn("Tween", self.frame_tween, color=THEME["accent2"]))
        tl_controls.add_widget(Label(text="FPS", size_hint_x=None, width=dp(36), color=THEME["muted"]))
        self.fps_slider = Slider(min=2, max=30, value=self.project["fps"], size_hint_x=0.35)
        self.fps_lab = Label(text=str(self.project["fps"]), size_hint_x=None, width=dp(36), color=THEME["text"])
        def on_fps(inst, val):
            self.project["fps"] = int(val)
            self.fps_lab.text = str(int(val))
        self.fps_slider.bind(value=on_fps)
        tl_controls.add_widget(self.fps_slider)
        tl_controls.add_widget(self.fps_lab)
        tl.add_widget(tl_controls)

        self.frame_bar = GridLayout(rows=1, spacing=dp(4), size_hint_x=None, padding=dp(2))
        self.frame_bar.bind(minimum_width=self.frame_bar.setter("width"))
        frames_scroll = ScrollView(do_scroll_y=False, bar_color=THEME["accent"])
        frames_scroll.add_widget(self.frame_bar)
        tl.add_widget(frames_scroll)
        root.add_widget(tl)

        self.status_label = Label(text="Готово. Выберите инструмент и рисуйте пальцем. "
                                       "Гайд — кнопка справа вверху.",
                                  size_hint_y=None, height=dp(24), color=THEME["muted"],
                                  halign="left", font_size="12sp")
        self.status_label.bind(size=self.status_label.setter("text_size"))
        root.add_widget(self.status_label)

        self.rebuild_frame_bar()
        self.rebuild_layer_list()
        return root

    def rebuild_frame_bar(self):
        self.frame_bar.clear_widgets()
        cur = self.project["current_frame"]
        for i in range(len(self.project["frames"])):
            frame = self.project["frames"][i]
            has = any(l["objects"] for l in frame["layers"])
            b = Button(text=str(i + 1), size_hint_x=None, width=dp(46), background_normal="",
                       color=THEME["text"], bold=(i == cur))
            if i == cur:
                b.background_color = THEME["accent"]
                b.color = (0.05, 0.08, 0.12, 1)
            elif has:
                b.background_color = THEME["panel2"]
            else:
                b.background_color = (0.13, 0.15, 0.19, 1)
            b.bind(on_release=lambda inst, idx=i: self.frame_select(idx))
            self.frame_bar.add_widget(b)

    def rebuild_layer_list(self):
        self.layer_list.clear_widgets()
        fr = self.current_frame()
        active = self.project["active_layer"]
        for i, layer in enumerate(reversed(fr["layers"])):
            real = len(fr["layers"]) - 1 - i
            text = ("● " if real == active else "   ") + layer["name"]
            if not layer.get("visible", True):
                text += " (скрыт)"
            b = Button(text=text, size_hint_y=None, height=dp(36), background_normal="",
                       background_color=THEME["accent"] if real == active else THEME["panel2"],
                       color=(0.05, 0.08, 0.12, 1) if real == active else THEME["text"],
                       halign="left")
            b.bind(on_release=lambda inst, idx=real: self.select_layer(idx))
            self.layer_list.add_widget(b)

    def select_layer(self, idx):
        self.project["active_layer"] = idx
        self.rebuild_layer_list()


if __name__ == "__main__":
    try:
        AnimateStudioApp().run()
    except Exception:
        text = traceback.format_exc()
        _write_crash_log(text)
        # Последний шанс показать ошибку на экране, если Kivy уже работает.
        try:
            from kivy.uix.label import Label as _L
            from kivy.uix.boxlayout import BoxLayout as _B
            from kivy.app import App as _A

            class _CrashApp(_A):
                def build(self):
                    b = _B(orientation="vertical", padding=16)
                    b.add_widget(_L(text="Ошибка Animate Studio:\n\n" + text,
                                    color=(1, 0.4, 0.3, 1), halign="left", valign="top"))
                    return b

            _CrashApp().run()
        except Exception:
            pass
        raise SystemExit(1)
