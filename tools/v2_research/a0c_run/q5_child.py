"""Q5 child: one QWebEngineView on about:blank, off-screen, exits on loadFinished. Run by q5_measure.py only."""
import ctypes
import json
import sys
import time
from ctypes import wintypes

T0 = time.perf_counter()

from PySide6.QtCore import Qt, QUrl, QTimer
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineWidgets import QWebEngineView


class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


def peak_working_set_mb():
    kernel32 = ctypes.WinDLL("kernel32")
    psapi = ctypes.WinDLL("psapi")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        return None
    return round(pmc.PeakWorkingSetSize / 2 ** 20, 1)


app = QApplication(sys.argv)
view = QWebEngineView()
view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
view.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
view.move(-3000, -3000)
result = {"load_ok": None, "t_shown_s": None, "t_loaded_s": None}


def finish(ok):
    result["load_ok"] = ok
    result["t_loaded_s"] = round(time.perf_counter() - T0, 3)
    result["peak_ws_mb"] = peak_working_set_mb()
    print("RESULT " + json.dumps(result), flush=True)
    app.quit()


view.loadFinished.connect(finish)
QTimer.singleShot(60000, lambda: finish("timeout"))
view.show()
result["t_shown_s"] = round(time.perf_counter() - T0, 3)
view.setUrl(QUrl("about:blank"))
sys.exit(app.exec())
