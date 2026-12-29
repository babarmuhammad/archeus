"""Q2 runner: Silero VAD (vad-web NonRealTimeVAD) in QtWebEngine under a test CSP. Run ONLY with the scratch venv python.

Usage: [Q2_FIX=threads] [Q2_HARD_MS=ms] q2_run.py <arm a|b> <page dir> <clip.flac> <out.json> [seconds=60]
  arm a: the product CSP (archeus/api/auth.py) plus 'wasm-unsafe-eval' in script-src   (test arm)
  arm b: the product CSP unchanged                                                       (control)
  Q2_FIX=threads: ort.env.wasm.numThreads = 1 and proxy = false before the session (diagnosis step 1).
The page is served by a custom scheme handler (a0c://page/), not file://, so 'self' is the scheme origin and
the CSP meta tag is enforced (file:// origins are not a reliable 'self' in Chromium). Page dir holds
vad/ (vad-web dist + model) and ort/ (onnxruntime-web dist), copied there by the caller.
The clip is a LibriSpeech FLAC: its bytes go to the page, which decodes it, pads 2 s of silence each side and
resamples to 16 kHz with OfflineAudioContext. No microphone. Off-screen window, never takes focus.
"""
import base64
import ctypes
import json
import os
import re
import sys
import time
from ctypes import wintypes

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QTimer, Qt, QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestJob,
                                     QWebEngineUrlScheme, QWebEngineUrlSchemeHandler)
from PySide6.QtWebEngineWidgets import QWebEngineView

from a0c_common import arm_csp

SCHEME = b"a0c"
SAMPLE_RATE = 16000
HARD_LIMIT_MS = int(os.environ.get("Q2_HARD_MS", "240000"))

FLAGS = {
    "base": "--disable-renderer-backgrounding --disable-background-timer-throttling "
            "--disable-backgrounding-occluded-windows",
    "full": "--disable-background-timer-throttling --disable-backgrounding-occluded-windows "
            "--disable-renderer-backgrounding --disable-features=IntensiveWakeUpThrottling,CalculateNativeWinOcclusion",
}

PAGE_JS = r"""
window.__phase1 = null; window.__stop = false; window.__loopRuns = 0; window.__pageT0 = performance.now(); window.__csp = [];
document.addEventListener("securitypolicyviolation", (e) => window.__csp.push({directive: e.violatedDirective, effective: e.effectiveDirective, blocked: e.blockedURI, sample: e.sample}));
function setStage(s) { window.__stage = s; console.log("Q2 stage: " + s); }
setStage("start");
function b64u8(b64) {
  const bin = atob(b64); const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  return u8;
}
const PAD = 2;
async function prepAudio(b64) {
  const dec = await new OfflineAudioContext(1, 1, 16000).decodeAudioData(b64u8(b64).buffer);
  if (dec.duration < 2 || dec.duration > 15) throw new Error("clip duration out of range: " + dec.duration);
  const oc = new OfflineAudioContext(1, Math.ceil((dec.duration + 2 * PAD) * 16000), 16000);
  const src = oc.createBufferSource(); src.buffer = dec; src.connect(oc.destination); src.start(PAD);
  return {samples: (await oc.startRendering()).getChannelData(0), clip_s: dec.duration};
}
async function wasmProbe() {
  try { await WebAssembly.compile(new Uint8Array([0, 97, 115, 109, 1, 0, 0, 0])); return "allowed"; }
  catch (e) { return "refused: " + e.name + ": " + String(e.message).slice(0, 600); }
}
const FRAME_MS = 1536 / 16;
const sleepMs = (ms) => new Promise((r) => setTimeout(r, ms));
async function pacedPass(v, audio) {
  const N = 1536, fp = v.frameProcessor;
  const total = Math.ceil(audio.length / N) * N;
  const padded = new Float32Array(total); padded.set(audio);
  const pass = {events: [], segments: [], first_frame_ms: null, page_t0: null, frames: 0, max_late_ms: 0, wall_ms: 0, audio_s: audio.length / 16000};
  const t0 = performance.now();
  pass.page_t0 = Math.round(t0 - window.__pageT0);
  let start = 0;
  const ev = (msg, audioS) => pass.events.push({msg, audio_ms: Math.round(audioS * 1000), at_ms: Math.round(performance.now() - t0)});
  for (let fi = 0; fi * N < total; fi++) {
    const late = performance.now() - (t0 + fi * FRAME_MS);
    if (late < 0) await sleepMs(-late); else pass.max_late_ms = Math.max(pass.max_late_ms, Math.round(late));
    const msgs = [];
    await fp.process(padded.subarray(fi * N, (fi + 1) * N), (e) => msgs.push(e));
    if (pass.first_frame_ms === null) pass.first_frame_ms = Math.round(performance.now() - t0);
    pass.frames++;
    for (const e of msgs) {
      if (e.msg === vad.Message.SpeechStart) { start = fi * N / 16000; ev("start", start); }
      else if (e.msg === vad.Message.SpeechEnd) { const end = (fi + 1) * N / 16000; ev("end", end); pass.segments.push({start, end}); }
    }
  }
  const msgs = [];
  fp.endSegment((e) => msgs.push(e));
  for (const e of msgs) if (e.msg === vad.Message.SpeechEnd) { ev("end", audio.length / 16000); pass.segments.push({start, end: audio.length / 16000}); }
  pass.wall_ms = Math.round(performance.now() - t0);
  return pass;
}
async function* frameRun(v, audio) {
  const N = 1536, fp = v.frameProcessor;
  const total = Math.ceil(audio.length / N) * N;
  const padded = new Float32Array(total); padded.set(audio);
  let start = 0, end = 0, fi = 0;
  for (; fi * N < total; fi++) {
    const msgs = [];
    await fp.process(padded.subarray(fi * N, (fi + 1) * N), (e) => msgs.push(e));
    for (const e of msgs) {
      if (e.msg === vad.Message.SpeechStart) start = (fi * N) / 16;
      else if (e.msg === vad.Message.SpeechEnd) { end = ((fi + 1) * N) / 16; yield {audio: e.audio, start, end}; }
    }
    if (fi % 100 === 0) console.log("Q2 frame " + fi + "/" + total / N);
  }
  const msgs = [];
  fp.endSegment((e) => msgs.push(e));
  for (const e of msgs) if (e.msg === vad.Message.SpeechEnd) yield {audio: e.audio, start, end: (fi * N) / 16};
}
async function runVad(b64) {
  console.log("Q2 env vis=" + document.visibilityState + " hidden=" + document.hidden +
              " coi=" + self.crossOriginIsolated + " sab=" + typeof SharedArrayBuffer);
  let hbLast = performance.now();
  window.__hb = setInterval(() => {
    const now = performance.now();
    console.log("Q2 hb t=" + Math.round(now - window.__pageT0) + " gap=" + Math.round(now - hbLast) +
                " stage=" + window.__stage + " vis=" + document.visibilityState);
    hbLast = now;
  }, 500);
  const out = {wasm: await wasmProbe(), error: null, segments: []};
  out.env = {crossOriginIsolated: self.crossOriginIsolated, SharedArrayBuffer: typeof SharedArrayBuffer,
             ort_version: (typeof ort !== "undefined" && ort.env && ort.env.versions) ? ort.env.versions.web : null,
             threads_fix: !!window.Q2_THREADS_FIX};
  try {
    const t0 = performance.now();
    setStage("loading model");
    const guard = (p, ms) => Promise.race([p, new Promise((_, rej) =>
      setTimeout(() => rej(new Error("timeout after " + ms + " ms at stage: " + window.__stage)), ms))]);
    if (window.Q2_THREADS_FIX) { ort.env.wasm.numThreads = 1; ort.env.wasm.proxy = false; }
    const v = await guard(vad.NonRealTimeVAD.new({
      baseAssetPath: "./vad/", onnxWASMBasePath: "./ort/"
    }), 40000);
    setStage("decoding clip");
    const prep = await guard(prepAudio(b64), 30000);
    const audio = prep.samples;
    out.clip_s = prep.clip_s; out.padded_s = audio.length / 16000;
    setStage("running");
    out.model_load_ms = Math.round(performance.now() - t0);
    if (window.Q2_PACED) {
      window.__paced = [];
      const p0 = await guard(pacedPass(v, audio), 60000);
      window.__paced.push(p0);
      Object.assign(out, {segments: p0.segments, first_yield_ms: p0.first_frame_ms,
        page_to_first_result_ms: p0.page_t0 + p0.first_frame_ms, run_ms: p0.wall_ms, audio_s: audio.length / 16000});
      window.__phase1 = out;
      while (!window.__stop) {
        window.__paced.push(await pacedPass(v, audio));
        window.__loopRuns++;
      }
      return;
    }
    const t1 = performance.now(); out.first_yield_ms = null; out.page_to_first_result_ms = null;
    await guard((async () => {
      const it = window.Q2_FRAMES ? frameRun(v, audio) : v.run(audio, 16000);
      for await (const s of it) {
        if (out.first_yield_ms === null) {
          out.first_yield_ms = Math.round(performance.now() - t1);
          out.page_to_first_result_ms = Math.round(performance.now() - window.__pageT0);
        }
        out.segments.push({start: s.start, end: s.end});
        console.log("Q2 segment " + s.start + "-" + s.end);
      }
    })(), 60000);
    out.run_ms = Math.round(performance.now() - t1);
    out.audio_s = audio.length / 16000;
    window.__phase1 = out;
    while (!window.__stop) {
      for await (const s of v.run(audio, 16000)) {}
      window.__loopRuns++;
      await new Promise((r) => setTimeout(r, 0));  // v.run awaits only microtasks: without a macrotask yield __stop and page evaluate never run
    }
  } catch (e) {
    out.error = String(e && e.message ? e.message : e).slice(0, 400);
    window.__loop_error = out.error;
    window.__phase1 = out;
  }
}
"""


MIME = {".html": "text/html", ".js": "application/javascript", ".mjs": "text/javascript",
        ".wasm": "application/wasm", ".onnx": "application/octet-stream", ".json": "application/json"}


class Handler(QWebEngineUrlSchemeHandler):
    def __init__(self, root):
        super().__init__()
        self.root = os.path.abspath(root)
        self.keep = []

    def requestStarted(self, job):
        rel = job.requestUrl().path().lstrip("/")
        full = os.path.abspath(os.path.join(self.root, rel))
        if not full.startswith(self.root + os.sep) or not os.path.isfile(full):
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
            return
        data = open(full, "rb").read()
        buf = QBuffer(self)
        buf.setData(QByteArray(data))
        buf.open(QIODevice.OpenModeFlag.ReadOnly)
        self.keep.append(buf)
        job.reply(MIME.get(os.path.splitext(full)[1].lower(), "application/octet-stream").encode(), buf)


CONSOLE = []


class Page(QWebEnginePage):
    def javaScriptConsoleMessage(self, level, message, line, source):
        CONSOLE.append({"level": str(level), "line": line, "msg": message[:500]})
        print("CONSOLE " + message[:200], file=sys.stderr, flush=True)


# --- process CPU and RAM by PID (stdlib ctypes; the venv has no psutil) ---
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
psapi = ctypes.WinDLL("psapi")
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
PROCESS_QUERY_LIMITED = 0x1000
TH32CS_SNAPPROCESS = 0x2
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_wchar * 260)]


class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]


def process_table():
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    table = {}
    entry = PROCESSENTRY32W()
    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
    ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
    while ok:
        table[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
        ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    kernel32.CloseHandle(snap)
    return table


def tree_pids(root_pid):
    table = process_table()
    pids, todo = [root_pid], [root_pid]
    while todo:
        p = todo.pop()
        for pid, (parent, _name) in table.items():
            if parent == p and pid not in pids:
                pids.append(pid)
                todo.append(pid)
    return {pid: table.get(pid, (0, "?"))[1] for pid in pids}


def cpu_seconds(pid):
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED, False, pid)
    if not h:
        return None
    try:
        c, e, k, u = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if not kernel32.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u)):
            return None
        to_s = lambda ft: (ft.dwHighDateTime << 32 | ft.dwLowDateTime) / 1e7
        return to_s(k) + to_s(u)
    finally:
        kernel32.CloseHandle(h)


def working_set_mb(pid):
    h = kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    if not h:
        return None
    try:
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        if not psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
            return None
        return round(pmc.WorkingSetSize / 2 ** 20, 1)
    finally:
        kernel32.CloseHandle(h)


def sample(pids):
    return {pid: cpu_seconds(pid) for pid in pids}


def main(arm, page_dir, clip, out_path, seconds):
    page_dir = os.path.abspath(page_dir)
    with open(clip, "rb") as fh:
        payload = base64.b64encode(fh.read()).decode("ascii")
    csp = arm_csp(arm)
    fix = os.environ.get("Q2_FIX", "none")
    paced = os.environ.get("Q2_PACED") == "1"
    with open(os.path.join(page_dir, "run.js"), "w", encoding="utf-8") as fh:
        fh.write(PAGE_JS)
    # WHY: a flag file, not an inline script: 'self' without 'unsafe-inline' would block an inline one.
    with open(os.path.join(page_dir, "flags.js"), "w", encoding="utf-8") as fh:
        fh.write("window.Q2_THREADS_FIX = %s;\nwindow.Q2_FRAMES = %s;\nwindow.Q2_PACED = %s;\n"
                 % ("true" if fix == "threads" else "false",
                    "true" if os.environ.get("Q2_FRAMES") == "1" else "false",
                    "true" if paced else "false"))
    html = ("<!DOCTYPE html><html><head><meta charset=\"utf-8\">"
            "<meta http-equiv=\"Content-Security-Policy\" content=\"%s\"></head><body>"
            "<script src=\"./flags.js\"></script>"
            "<script src=\"./ort/ort.min.js\"></script><script src=\"./vad/bundle.min.js\"></script>"
            "<script src=\"./run.js\"></script></body></html>" % csp)
    page_name = "index-%s-%s%s.html" % (arm, fix, "-paced" if paced else "")
    with open(os.path.join(page_dir, page_name), "w", encoding="utf-8") as fh:
        fh.write(html)

    result = {"arm": arm, "csp": csp, "fix": fix, "audio": os.path.basename(clip),
              "seconds_requested": seconds, "page": "a0c://page/" + page_name, "paced_mode": paced, "phase1": None,
              "cpu": None, "stop_reason": None}
    t_start = time.perf_counter()
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    profile = QWebEngineProfile.defaultProfile()
    handler = Handler(page_dir)
    profile.installUrlSchemeHandler(SCHEME, handler)
    view = QWebEngineView()
    view.setPage(Page(profile, view))
    view.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    view.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus)
    view.move(-3000, -3000)
    state = {"cpu_start": None, "t_cpu": None, "pids_start": None, "done": False}

    def finish(reason):
        if state["done"]:
            return
        state["done"] = True
        result["stop_reason"] = reason
        result["console"] = CONSOLE
        result["directives_named"] = sorted({m.group(1) for c in CONSOLE
                                             for m in re.finditer(r"directive[^\"]*\"([a-z-]+)", c["msg"])})
        result["wall_s"] = round(time.perf_counter() - t_start, 2)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
        print("RESULT " + json.dumps({k: result[k] for k in ("arm", "stop_reason", "phase1")}), flush=True)
        # WHY: QtWebEngine teardown can block on the renderer; the JSON is already written, so exit hard.
        os._exit(0)

    def cpu_end():
        pids_end = tree_pids(os.getpid())
        end = sample(pids_end)
        window = time.perf_counter() - state["t_cpu"]
        delta = {}
        for pid, c1 in end.items():
            # WHY: a child spawned after cpu_begin is not in cpu_start; its whole CPU time is inside the window.
            c0 = state["cpu_start"].get(pid, 0.0)
            if c1 is not None:
                delta[pid] = c1 - c0
        cores = os.cpu_count() or 1
        total = sum(delta.values())
        result["cpu"] = {
            "window_s": round(window, 2), "cores": cores,
            "cpu_seconds_total": round(total, 2),
            "cpu_pct_of_one_core": round(100 * total / window, 2),
            "cpu_pct_of_total_machine": round(100 * total / (window * cores), 2),
            "cpu_s_by_pid": {str(pid): round(d, 2) for pid, d in delta.items()},
            "pids_start": state["pids_start"], "pids_end": pids_end,
            "rss_mb_end": {str(pid): working_set_mb(pid) for pid in pids_end},
            "rss_mb_sum_end": round(sum(v or 0 for v in (working_set_mb(p) for p in pids_end)), 1),
            "loop_runs": None,
        }

    def cpu_begin():
        state["t_cpu"] = time.perf_counter()
        state["pids_start"] = tree_pids(os.getpid())
        state["cpu_start"] = sample(state["pids_start"])

    def poll():
        view.page().runJavaScript("window.__phase1 ? JSON.stringify(window.__phase1) : null", on_phase1)

    def on_phase1(text):
        if text is None or state["done"]:
            return
        if result["phase1"] is None:
            try:
                parsed = json.loads(text)
            except (TypeError, ValueError):
                result["poll_raw"] = repr(text)[:300]
                print("POLL RAW " + repr(text)[:200], file=sys.stderr, flush=True)
                return
            result["phase1"] = parsed
            if result["phase1"].get("error"):
                collect_then("model or run error")
                return
            cpu_begin()
            QTimer.singleShot(seconds * 1000, measure_end)

    def collect_then(reason):
        def got(text):
            if text:
                result.update(json.loads(text))
            finish(reason)
        view.page().runJavaScript("JSON.stringify({paced: window.__paced || null, csp: window.__csp || [], "
                                  "loop_error: window.__loop_error || null})", got)

    def measure_end():
        view.page().runJavaScript("window.__loopRuns", lambda n: (result.update(loop_runs_so_far=n)))
        cpu_end()
        view.page().runJavaScript("window.__stop = true", lambda _: collect_then("measured"))

    def on_load(ok):
        result["load_ok"] = ok
        if not ok:
            finish("page load failed")
            return
        if os.environ.get("Q2_LIFECYCLE") == "1":
            view.page().setLifecycleState(QWebEnginePage.LifecycleState.Active)
            view.setVisible(True)
        view.page().runJavaScript("runVad('%s')" % payload)
        poll_timer.start()

    poll_timer = QTimer()
    poll_timer.setInterval(300)
    poll_timer.timeout.connect(poll)
    QTimer.singleShot(HARD_LIMIT_MS, lambda: finish("hard time limit"))
    view.loadFinished.connect(on_load)
    try:
        view.show()
        view.load(QUrl("a0c://page/" + page_name))
        app.exec()
    finally:
        poll_timer.stop()
        view.hide()
        view.deleteLater()
        app.processEvents()


if __name__ == "__main__":
    # WHY: an off-screen, never-focused view is treated as background, so Chromium freezes its timers and
    # the first await never resumes (fyq830 debug runs). These switches keep the page running (same as session.mjs).
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = FLAGS[os.environ.get("Q2_FLAGS", "base")]
    arm_arg, page_arg, clip_arg, out_arg = sys.argv[1:5]
    secs = int(sys.argv[5]) if len(sys.argv) > 5 else 60
    if arm_arg not in ("a", "b"):
        raise SystemExit("arm must be a or b")
    registration = QWebEngineUrlScheme(SCHEME)
    registration.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    registration.setFlags(QWebEngineUrlScheme.Flag.SecureScheme | QWebEngineUrlScheme.Flag.LocalScheme
                          | QWebEngineUrlScheme.Flag.LocalAccessAllowed | QWebEngineUrlScheme.Flag.CorsEnabled
                          | QWebEngineUrlScheme.Flag.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(registration)
    main(arm_arg, page_arg, clip_arg, out_arg, secs)
