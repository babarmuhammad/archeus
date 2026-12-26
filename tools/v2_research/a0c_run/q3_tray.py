"""Q3: idle counts with and without a QSystemTrayIcon. Run ONLY with the scratch venv python.

Usage: q3_tray.py <tray 1|0> <seconds> <out.json>
Gate (design note Q3, card fyq853): the wrapper counts from page start every requestAnimationFrame call, every
setInterval call, and every setTimeout call made from inside a timer callback (a re-armed chain). Once per second over
the idle window, Python samples document.getAnimations().length and the counters (no page timer runs for the sampling).
Gated on the idle window (the counts after the page loaded); page-start totals are recorded too.
Recorded only: Qt timer and paint events, process CPU, one-shot setTimeout calls.
"""
import json
import sys
import time

from PySide6.QtCore import Qt, QEvent, QObject, QTimer
from PySide6.QtWidgets import QApplication, QStyle, QSystemTrayIcon
from PySide6.QtWebEngineCore import QWebEngineScript
from PySide6.QtWebEngineWidgets import QWebEngineView

WRAPPER = """
window.__c = {raf: 0, setInterval: 0, rearm: 0, oneshot: 0};
let __inTimer = 0;
const __cb = (f) => typeof f === 'function'
    ? function (...a) { __inTimer++; try { return f.apply(this, a); } finally { __inTimer--; } }
    : f;
const _raf = window.requestAnimationFrame.bind(window);
window.requestAnimationFrame = function (f) { __c.raf++; return _raf(f); };
const _si = window.setInterval;
window.setInterval = function (f, t, ...a) { __c.setInterval++; return _si(__cb(f), t, ...a); };
const _st = window.setTimeout;
window.setTimeout = function (f, t, ...a) {
    if (__inTimer) __c.rearm++; else __c.oneshot++;
    return _st(__cb(f), t, ...a);
};
"""
SAMPLE = "JSON.stringify({c: window.__c || null, anim: document.getAnimations().length})"
PAGE = "<!DOCTYPE html><html><body>idle</body></html>"
GATED = ("raf", "setInterval", "rearm")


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


def analyse(series):
    samples = [s for s in series if s.get("c")]
    if not samples:
        return {"reason": "counter not installed in the page (no sample)"}
    base, last = samples[0]["c"], samples[-1]["c"]
    idle = {k: last[k] - base[k] for k in base}
    gated = {k: idle[k] for k in GATED}
    gated["running_animations_max"] = max(s["anim"] for s in samples)
    return {
        "samples": len(samples),
        "idle_window_counts": idle,
        "page_start_totals": last,
        "gated_idle_counts": gated,
        "running_animations_per_sample": [s["anim"] for s in samples],
        "series": samples,
    }


def verdict(res, tray_shown):
    if "gated_idle_counts" not in res:
        return "INCONCLUSIVE", res.get("reason", "no samples")
    bad = {k: v for k, v in res["gated_idle_counts"].items() if v}
    if bad:
        return "FAIL", "nonzero idle counts: " + json.dumps(bad)
    if not tray_shown:
        return "INCONCLUSIVE", "tray arm without a tray (isSystemTrayAvailable false or tray off)"
    if not res.get("tray_visible_after_reshow"):
        return "FAIL", "icon not visible after re-show"
    return "PASS", ("zero animation frames, zero running animations and zero repeating timers over 120 s idle "
                    "with the tray shown; the icon is present after re-show")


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
    series = []
    state = {"started": False, "done": False}
    sampler = QTimer()
    sampler.setInterval(1000)

    def on_sample(raw):
        if raw and not state["done"]:
            series.append(json.loads(raw))

    def tick():
        view.page().runJavaScript(SAMPLE, 0, on_sample)

    def finish(raw=None):
        if state["done"]:
            return
        on_sample(raw)
        state["done"] = True
        sampler.stop()
        counter.active = False
        result.update(analyse(series))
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
        result["verdict"], result["verdict_basis"] = verdict(result, tray is not None)
        view.hide()
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
        print("RESULT " + json.dumps({k: v for k, v in result.items() if k != "series"}), flush=True)
        app.quit()

    def on_loaded(ok):
        if state["started"]:
            return
        state["started"] = True
        result["page_load_ok"] = ok
        counter.active = True
        sampler.timeout.connect(tick)
        sampler.start()
        tick()
        QTimer.singleShot(seconds * 1000, lambda: view.page().runJavaScript(SAMPLE, 0, finish))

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
