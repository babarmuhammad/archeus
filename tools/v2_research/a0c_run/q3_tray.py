"""Q3: idle counts with and without a QSystemTrayIcon. Run ONLY with the scratch venv python.

Usage: q3_tray.py <tray 1|0> <seconds> <out.json>
Gate (design note Q3): page counters in an off-screen QWebEngineView (rAF calls, setInterval and setTimeout
calls, running animations). Recorded only: Qt QEvent.Timer and Paint counts app-wide, process CPU.
"""
import json
import sys
import time

from PySide6.QtCore import Qt, QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication, QStyle, QSystemTrayIcon
from PySide6.QtWebEngineCore import QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView

WRAPPER = """
window.__c = {raf: 0, setInterval: 0, setTimeout: 0};
const _raf = window.requestAnimationFrame.bind(window);
window.requestAnimationFrame = function (f) { __c.raf++; return _raf(f); };
const _si = window.setInterval;
window.setInterval = function (f, t, ...a) { __c.setInterval++; return _si(f, t, ...a); };
const _st = window.setTimeout;
window.setTimeout = function (f, t, ...a) { __c.setTimeout++; return _st(f, t, ...a); };
"""
PAGE = "<!DOCTYPE html><html><body>idle</body></html>"


class Counter(QObject):
    def __init__(self):
        super().__init__()
        self.active = False
        self.timer = 0
        self.paint = 0

    def eventFilter(self, _obj, ev):
        if self.active:
            if ev.type() == QEvent.Type.Timer:
                self.timer += 1
            elif ev.type() == QEvent.Type.Paint:
                self.paint += 1
        return False


def main(tray_on, seconds, out_path):
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    counter = Counter()
    app.installEventFilter(counter)
    result = {"tray_arm": tray_on, "seconds": seconds,
              "tray_available": QSystemTrayIcon.isSystemTrayAvailable()}
    tray = None
    if tray_on and result["tray_available"]:
        tray = QSystemTrayIcon(app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        tray.show()
    view = QWebEngineView()
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
    view.move(-3000, -3000)
    script = QWebEngineScript()
    script.setName("a0c-q3-counter")
    script.setSourceCode(WRAPPER)
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    script.setRunsOnSubFrames(False)
    view.page().scripts().insert(script)
    state = {"started": False}

    def finish(page_json=None):
        if state.get("done"):
            return
        state["done"] = True
        counter.active = False
        result["page_counts"] = json.loads(page_json) if page_json else None
        result["qt_timer_events"] = counter.timer
        result["qt_paint_events"] = counter.paint
        cpu0 = state.get("cpu0")
        result["cpu_process_s"] = round(time.process_time() - cpu0, 3) if cpu0 is not None else None
        result["cpu_note"] = "main process only; the QtWebEngine renderer process is not included"
        if tray is not None:
            tray.hide()
            tray.show()
            result["tray_visible_after_reshow"] = tray.isVisible()
            tray.hide()
        view.hide()
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
        print("RESULT " + json.dumps(result), flush=True)
        app.quit()

    def measure():
        counter.active = False
        view.page().runJavaScript(
            "JSON.stringify({c: window.__c, anim: document.getAnimations().length})", 0, finish)

    def on_loaded(ok):
        if state["started"]:
            return
        state["started"] = True
        result["page_load_ok"] = ok
        counter.active = True
        QTimer.singleShot(seconds * 1000, measure)

    state["cpu0"] = time.process_time()
    view.loadFinished.connect(on_loaded)
    QTimer.singleShot((seconds + 90) * 1000, lambda: (result.update(hard_limit=True), finish()))
    view.show()
    view.setHtml(PAGE)
    try:
        sys.exit(app.exec())
    finally:
        if tray is not None:
            tray.hide()


if __name__ == "__main__":
    main(sys.argv[1] == "1", int(sys.argv[2]), sys.argv[3])
