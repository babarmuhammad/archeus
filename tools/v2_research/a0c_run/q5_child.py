"""Q5 child: one QWebEngineView on about:blank, off-screen, never focused. Run by q5_measure.py only.

Prints one line RESULT {json}: first paint of the view (wall clock, measured from the parent's spawn time passed in
A0C_SPAWN), load time, and the size of the distinct venv files loaded by this process and its QtWebEngineProcess children.
"""
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes

T0 = time.perf_counter()
OFFSET = time.time() - T0
SPAWN = float(os.environ.get("A0C_SPAWN", "0") or 0)
VENV = os.path.normcase(os.path.abspath(sys.prefix))
APP_NAME = "archeus-a0c-q5-scratch"
ORG_NAME = "archeus-a0c-scratch"

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QStandardPaths, QTimer, QUrl, Qt
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QApplication, QWidget
from PySide6.QtWebEngineWidgets import QWebEngineView

QCoreApplication.setOrganizationName(ORG_NAME)
QCoreApplication.setApplicationName(APP_NAME)

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi")
kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetCurrentProcess.restype = wintypes.HANDLE
psapi.EnumProcessModules.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE), wintypes.DWORD,
                                     ctypes.POINTER(wintypes.DWORD)]
psapi.GetModuleFileNameExW.argtypes = [wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]


class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


def peak_working_set_mb():
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        return None
    return round(pmc.PeakWorkingSetSize / 2 ** 20, 1)


def child_pids(ppid, exe_name):
    snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(entry)
    found = []
    ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
    while ok:
        if entry.th32ParentProcessID == ppid and entry.szExeFile.lower() == exe_name.lower():
            found.append(entry.th32ProcessID)
        ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    kernel32.CloseHandle(snap)
    return found


def module_files(pid):
    handle = kernel32.OpenProcess(0x0410, False, pid)  # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
    if not handle:
        return []
    try:
        mods = (wintypes.HMODULE * 1024)()
        needed = wintypes.DWORD()
        if not psapi.EnumProcessModules(handle, mods, ctypes.sizeof(mods), ctypes.byref(needed)):
            return []
        buf = ctypes.create_unicode_buffer(1024)
        count = min(needed.value // ctypes.sizeof(wintypes.HMODULE), 1024)
        names = []
        for i in range(count):
            if psapi.GetModuleFileNameExW(handle, mods[i], buf, 1024):
                names.append(buf.value)
        return names
    finally:
        kernel32.CloseHandle(handle)


def loaded_venv_files():
    pids = {"child": os.getpid()}
    for n, pid in enumerate(child_pids(os.getpid(), "QtWebEngineProcess.exe")):
        pids[f"QtWebEngineProcess_{n}"] = pid
    seen = {}
    per_process = {}
    for label, pid in pids.items():
        names = module_files(pid)
        per_process[label] = len(names)
        for name in names:
            key = os.path.normcase(name)
            if key.startswith(VENV) and key not in seen and os.path.isfile(name):
                seen[key] = os.path.relpath(name, sys.prefix)
    total = sum(os.path.getsize(os.path.join(sys.prefix, rel)) for rel in seen.values())
    return {"processes": per_process, "distinct_venv_files": len(seen),
            "sum_MB": round(total / 2 ** 20, 1), "files": sorted(seen.values())}


app = QApplication(sys.argv)
cache_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
result = {"app_name": APP_NAME, "cache_dir_existed_at_start": os.path.isdir(cache_dir)}
view = QWebEngineView()
view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
view.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
view.move(-3000, -3000)
state = {"loaded": False, "done": False}


def finish(reason):
    if state["done"]:
        return
    state["done"] = True
    result["finish_reason"] = reason
    result.setdefault("first_paint_s", None)
    handle = view.windowHandle()
    result["window_visible"] = view.isVisible()
    result["window_exposed"] = bool(handle and handle.isExposed())
    result["peak_ws_mb"] = peak_working_set_mb()
    result["loaded_modules"] = loaded_venv_files()
    print("RESULT " + json.dumps(result), flush=True)
    app.quit()


def maybe_finish():
    if state["loaded"] and "first_paint_s" in result:
        finish("first paint and load finished")


class PaintWatch(QObject):
    def eventFilter(self, obj, event):
        if "first_paint_s" in result:
            return False
        paint = (event.type() == QEvent.Type.Paint and isinstance(obj, QWidget)
                 and (obj is view or view.isAncestorOf(obj)))
        expose = event.type() == QEvent.Type.Expose and isinstance(obj, QWindow) and obj.isExposed()
        if paint or expose:
            result["first_paint_s"] = round(time.perf_counter() + OFFSET - SPAWN, 3)
            result["first_paint_event"] = "paint" if paint else "expose"
            maybe_finish()
        return False


def on_loaded(ok):
    state["loaded"] = True
    result["load_ok"] = ok
    result["load_finished_s"] = round(time.perf_counter() + OFFSET - SPAWN, 3)
    QTimer.singleShot(2000, lambda: finish("loaded, no paint or expose within 2 s (window off-screen, not exposed)"))
    maybe_finish()


watch = PaintWatch()
app.installEventFilter(watch)
view.loadFinished.connect(on_loaded)
QTimer.singleShot(30000, lambda: finish("timeout 30 s"))
view.show()
view.setUrl(QUrl("about:blank"))
sys.exit(app.exec())
