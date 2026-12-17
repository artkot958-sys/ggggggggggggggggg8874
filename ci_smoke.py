#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI smoke-тест Animate Studio.

Запускается на раннере с QT_QPA_PLATFORM=offscreen:
импорт приложения, создание QApplication и главного окна.
При ошибке печатает traceback как workflow-аннотацию (::error::)
и сохраняет его в ci-smoke-report.txt для передачи через git.
"""
import sys
import traceback


def emit_error(title: str, message: str) -> None:
    msg = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    print(f"::error title={title}::{msg}", flush=True)


def main() -> int:
    try:
        import AnimateStudio as A  # noqa: F401
        from PyQt6.QtWidgets import QApplication

        app = QApplication([])
        win = A.MainWindow()
        win.show()
        app.processEvents()
        assert hasattr(win, "guide_dialog"), "no guide_dialog"
        assert len(A.GUIDE_HTML) > 3000, "guide html too short"
        assert "guide" in win.actions, "no guide action"
        title = win.windowTitle()
        with open("ci-smoke-report.txt", "w", encoding="utf-8") as fh:
            fh.write(f"SMOKE_OK\nwindowTitle={title}\n")
        print("SMOKE_OK", title.encode("ascii", "replace").decode("ascii"), flush=True)
        return 0
    except BaseException:
        tb = traceback.format_exc()
        try:
            with open("ci-smoke-report.txt", "w", encoding="utf-8") as fh:
                fh.write("SMOKE_FAIL\n")
                fh.write(tb)
        except OSError:
            pass
        emit_error("ci-smoke", tb[:30000])
        print(tb, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
