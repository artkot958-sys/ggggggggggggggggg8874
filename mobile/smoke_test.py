#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI smoke-тест мобильной версии: импорт, построение UI, проверка модели и tween.

Запуск (headless Linux/CI):  SDL_VIDEODRIVER=dummy KIVY_NO_ARGS=1 python mobile/smoke_test.py
"""
import os
import sys
import traceback

os.environ.setdefault("KIVY_NO_ARGS", "1")
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("KIVY_LOG_LEVEL", "critical")

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def emit_error(title, message):
    msg = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::error title={title}::{msg}", flush=True)


def main():
    try:
        # headless-режим: без окна dp()/sp() не должны требовать GL
        import kivy.metrics
        kivy.metrics.dpi2px = lambda value, unit: float(value)
        import kivy.base
        kivy.base.EventLoop.ensure_window = lambda *a, **k: None

        import main as M

        # модель проекта
        p = M.new_project()
        assert p["frames"] and p["frames"][0]["layers"]

        # объекты и hit-test
        o = M.new_object("rect", [(10, 10), (110, 90)], "#336699", "#FFFFFF", 4.0)
        assert M.hit_object(o, 60, 50) and not M.hit_object(o, 500, 500)

        # интерполяция цвета
        c = M.lerp_color("#000000", "#FFFFFF", 0.5)
        assert c.upper() in ("#808080", "#7F7F7F"), c

        # нормализация JSON
        raw = {"width": 800, "fps": 24,
               "frames": [{"layers": [{"objects": [
                   {"type": "stroke", "points": [[0, 0], [5, 5], [9, 2]]}]}]}]}
        np_ = M.normalize_project(raw)
        assert np_["width"] == 800 and np_["fps"] == 24

        # приложение: сборка UI без event loop
        app = M.AnimateStudioApp()
        root = app.build()
        assert root is not None

        # действия модели через API приложения
        app.set_tool("rect")
        app.add_object(M.new_object("rect", [(50, 50), (250, 180)], "#4CC2FF", "#EAF3FF", 4.0))
        app.frame_add_key()
        for o2 in app.current_layer()["objects"]:
            for pt in o2["points"]:
                pt[0] += 200
                pt[1] += 60
        app.frame_tween()
        assert len(app.project["frames"]) >= 7, "tween должен вставить промежуточные кадры"
        app.frame_select(0)
        app.undo()
        app.redo()
        app.refresh_all()

        # экспорт GIF/PNG через PIL
        app.project["width"] = 160
        app.project["height"] = 120
        img = app._render_frame_pil(0)
        assert img.size == (160, 120)
        out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ci_build")
        os.makedirs(out, exist_ok=True)
        img.save(os.path.join(out, "mobile_smoke_frame.png"))

        with open(os.path.join(out, "mobile-smoke-report.txt"), "w", encoding="utf-8") as fh:
            fh.write("MOBILE_SMOKE_OK\nframes=%d\n" % len(app.project["frames"]))
        print("MOBILE_SMOKE_OK", flush=True)
        return 0
    except BaseException:
        tb = traceback.format_exc()
        try:
            out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ci_build")
            os.makedirs(out, exist_ok=True)
            with open(os.path.join(out, "mobile-smoke-report.txt"), "w", encoding="utf-8") as fh:
                fh.write("MOBILE_SMOKE_FAIL\n" + tb)
        except OSError:
            pass
        emit_error("mobile-smoke", tb[:30000])
        print(tb, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
