"""Tests for the --no-network guard in tools/v2_research/a0a_bench.py. Fake adapters only.

The guard refuses before any socket leaves the process, so no test reaches a real address. The
originals are captured at import, before any guard exists: a test whose guard is missing fails on
the precondition check, it does not connect.
"""
import importlib.util
import json
import os
import pathlib
import socket
import sys
import types

import pytest

_BENCH = pathlib.Path(__file__).resolve().parents[2] / "tools" / "v2_research" / "a0a_bench.py"
_spec = importlib.util.spec_from_file_location("a0a_bench", _BENCH)
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)

ORIG_CONNECT = socket.socket.connect
# Held in a dict: a guard sweep rebinds module attributes that ARE these functions, so a bare
# module-level name would be swapped for the hook while the test still compares against it.
ORIG = {"create_connection": socket.create_connection, "getaddrinfo": socket.getaddrinfo}
LOOPBACK = ("127.0.0.1", 9)


def _clip(**over):
    row = {"audio": "clip1.wav", "reference": "a b c", "language": "en",
           "condition": "clean", "duration_s": 2.0}
    row.update(over)
    return row


def _manifest(tmp_path, rows=None):
    path = tmp_path / "m.jsonl"
    rows = rows or [_clip()]
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return str(path)


def _last_line(path):
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8").splitlines()[-1])["no_network"]


def _restored():
    return (socket.socket.connect is ORIG_CONNECT and socket.create_connection is ORIG["create_connection"]
            and socket.getaddrinfo is ORIG["getaddrinfo"])


def test_guard_refuses_and_records_create_connection():
    with bench.NoNetworkGuard() as guard:
        assert socket.create_connection is not ORIG["create_connection"]
        with pytest.raises(OSError):
            socket.create_connection(LOOPBACK, timeout=1)
    assert [a["call"] for a in guard.attempts] == ["socket.create_connection"]


def test_guard_refuses_and_records_getaddrinfo():
    with bench.NoNetworkGuard() as guard:
        assert socket.getaddrinfo is not ORIG["getaddrinfo"]
        with pytest.raises(OSError):
            socket.getaddrinfo("example.invalid", 443)
    assert [a["call"] for a in guard.attempts] == ["socket.getaddrinfo"]


def test_guard_refuses_and_records_socket_connect():
    with bench.NoNetworkGuard() as guard:
        assert socket.socket.connect is not ORIG_CONNECT
        with socket.socket() as sock:
            with pytest.raises(OSError):
                sock.connect(LOOPBACK)
    assert [a["call"] for a in guard.attempts] == ["socket.connect"]


def test_guard_is_gone_after_exit_even_on_error():
    with pytest.raises(RuntimeError):
        with bench.NoNetworkGuard():
            raise RuntimeError("engine blew up")
    assert _restored()


def test_clean_fake_gives_empty_attempts_and_exit_zero(tmp_path, monkeypatch):
    monkeypatch.setitem(bench.ENGINES, "faster-whisper", lambda audio: "a b c")
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", _manifest(tmp_path), "--engine", "faster-whisper",
                     "--out", str(out), "--no-network"])

    assert rc == 0
    net = _last_line(out)
    assert net["attempts"] == []
    assert net["limits"] == [bench.NATIVE_LIMIT]
    assert _restored()


def test_refused_connect_in_engine_fails_the_run_even_if_engine_swallows_it(tmp_path, monkeypatch):
    def engine(audio):
        assert socket.create_connection is not ORIG["create_connection"], "guard missing: refusing to connect"
        try:
            socket.create_connection(LOOPBACK, timeout=1)
        except OSError:
            return ""
        return "connected"

    monkeypatch.setitem(bench.ENGINES, "faster-whisper", engine)
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", _manifest(tmp_path), "--engine", "faster-whisper",
                     "--out", str(out), "--no-network"])

    assert rc == 1
    net = _last_line(out)
    assert [a["call"] for a in net["attempts"]] == ["socket.create_connection"]
    assert _restored()


def test_getaddrinfo_in_engine_is_recorded(tmp_path, monkeypatch):
    def engine(audio):
        assert socket.getaddrinfo is not ORIG["getaddrinfo"], "guard missing: refusing to resolve"
        try:
            socket.getaddrinfo("example.invalid", 443)
        except OSError:
            return ""
        return "resolved"

    monkeypatch.setitem(bench.ENGINES, "faster-whisper", engine)
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", _manifest(tmp_path), "--engine", "faster-whisper",
                     "--out", str(out), "--no-network"])

    assert rc == 1
    assert [a["call"] for a in _last_line(out)["attempts"]] == ["socket.getaddrinfo"]


def test_offline_env_is_set_before_faster_whisper_is_imported(tmp_path, monkeypatch):
    record = tmp_path / "import_env.txt"
    pkg = tmp_path / "pkgs" / "faster_whisper"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text(
        "import os, pathlib\n"
        f"pathlib.Path({str(record)!r}).write_text(os.environ.get('HF_HUB_OFFLINE', '') + ' '"
        " + os.environ.get('TRANSFORMERS_OFFLINE', ''), encoding='utf-8')\n"
        "class WhisperModel:\n"
        "    def __init__(self, *a, **k):\n"
        "        pass\n"
        "    def transcribe(self, path, language=None):\n"
        "        return [], None\n",
        encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path / "pkgs"))
    monkeypatch.delitem(sys.modules, "faster_whisper", raising=False)
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    monkeypatch.setattr(bench, "_MODELS", {})
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    monkeypatch.delenv("TRANSFORMERS_OFFLINE", raising=False)
    out = tmp_path / "out.jsonl"
    try:
        rc = bench.main(["--manifest", _manifest(tmp_path), "--engine", "faster-whisper",
                         "--out", str(out), "--model", str(model_dir), "--no-network"])
    finally:
        sys.modules.pop("faster_whisper", None)

    assert rc == 0
    assert record.read_text(encoding="utf-8") == "1 1"
    assert "HF_HUB_OFFLINE" not in os.environ
    assert "TRANSFORMERS_OFFLINE" not in os.environ


def test_whisper_cpp_child_gets_offline_env_and_limit_is_named(tmp_path, monkeypatch):
    record = tmp_path / "child_env.txt"
    script = tmp_path / "fake_whisper_cli.py"
    script.write_text(
        "import os, pathlib, sys\n"
        "args = sys.argv[1:]\n"
        f"pathlib.Path({str(record)!r}).write_text(os.environ.get('HF_HUB_OFFLINE', '') + ' '"
        " + os.environ.get('TRANSFORMERS_OFFLINE', ''), encoding='utf-8')\n"
        "base = args[args.index('-of') + 1]\n"
        "pathlib.Path(base + '.txt').write_text('a b c', encoding='utf-8')\n",
        encoding="utf-8")
    model = tmp_path / "ggml-base.bin"
    model.write_bytes(b"0")
    monkeypatch.setattr(bench, "_launch", lambda binary: [sys.executable, binary])
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", _manifest(tmp_path), "--engine", "whisper-cpp",
                     "--out", str(out), "--model", str(model), "--whisper-cpp", str(script),
                     "--no-network"])

    assert rc == 0
    assert record.read_text(encoding="utf-8") == "1 1"
    net = _last_line(out)
    assert net["limits"] == [bench.NATIVE_LIMIT, "subprocess not covered: use an OS firewall rule; offline env passed to the child but not proven to switch off its network"]
    assert net["attempts"] == []
    assert _restored()


def _with_udp(fn):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        return fn(sock)


HOOKS = [
    (socket.socket, "connect", lambda: _with_udp(lambda s: s.connect(LOOPBACK)), repr(LOOPBACK)),
    (socket.socket, "connect_ex", lambda: _with_udp(lambda s: s.connect_ex(LOOPBACK)), repr(LOOPBACK)),
    (socket.socket, "sendto", lambda: _with_udp(lambda s: s.sendto(b"x", LOOPBACK)), repr(LOOPBACK)),
    (socket.socket, "sendmsg", lambda: _with_udp(lambda s: s.sendmsg([b"x"], [], 0, LOOPBACK)), repr(LOOPBACK)),
    (socket, "create_connection", lambda: socket.create_connection(LOOPBACK, timeout=1), repr(LOOPBACK)),
    (socket, "getaddrinfo", lambda: socket.getaddrinfo("example.invalid", 443), repr(("example.invalid", 443))),
    (socket, "gethostbyname", lambda: socket.gethostbyname("example.invalid"), repr("example.invalid")),
    (socket, "gethostbyname_ex", lambda: socket.gethostbyname_ex("example.invalid"), repr("example.invalid")),
    (socket, "gethostbyaddr", lambda: socket.gethostbyaddr("127.0.0.1"), repr("127.0.0.1")),
    (socket, "getnameinfo", lambda: socket.getnameinfo(LOOPBACK, 0), repr(LOOPBACK)),
]
HOOK_IDS = [f"{owner.__name__}.{name}" for owner, name, _invoke, _target in HOOKS]


@pytest.mark.parametrize("owner,name,invoke,target", HOOKS, ids=HOOK_IDS)
def test_guard_refuses_and_records_each_hook(owner, name, invoke, target):
    orig = getattr(owner, name, None)
    with bench.NoNetworkGuard() as guard:
        assert getattr(owner, name, None) is not orig, "guard missing: refusing to reach a real address"
        with pytest.raises(OSError):
            invoke()
    assert guard.attempts == [{"call": f"socket.{name}", "target": target}]
    assert getattr(owner, name, None) is orig


def test_every_hook_is_restored_after_exception():
    before = [getattr(owner, name, None) for owner, name, _invoke, _target in HOOKS]
    with pytest.raises(RuntimeError):
        with bench.NoNetworkGuard():
            for (owner, name, _invoke, _target), orig in zip(HOOKS, before):
                assert getattr(owner, name, None) is not orig, "guard missing: hook not installed"
            raise RuntimeError("engine blew up")
    after = [getattr(owner, name, None) for owner, name, _invoke, _target in HOOKS]
    assert after == before


PREBOUND = [
    ("create_connection", lambda f: f(LOOPBACK, timeout=1), repr(LOOPBACK)),
    ("getaddrinfo", lambda f: f("example.invalid", 443), repr(("example.invalid", 443))),
    ("gethostbyname", lambda f: f("example.invalid"), repr("example.invalid")),
    ("gethostbyname_ex", lambda f: f("example.invalid"), repr("example.invalid")),
    ("gethostbyaddr", lambda f: f("127.0.0.1"), repr("127.0.0.1")),
    ("getnameinfo", lambda f: f(LOOPBACK, 0), repr(LOOPBACK)),
]


@pytest.mark.parametrize("name,call,target", PREBOUND, ids=[p[0] for p in PREBOUND])
def test_module_bound_before_enter_is_refused_recorded_and_restored(monkeypatch, name, call, target):
    pre = types.ModuleType("fyq1167_prebound")
    orig = getattr(socket, name)
    setattr(pre, name, orig)
    monkeypatch.setitem(sys.modules, "fyq1167_prebound", pre)
    with bench.NoNetworkGuard() as guard:
        assert getattr(pre, name) is not orig, "guard missing: pre-bound name still the real function"
        with pytest.raises(OSError):
            call(getattr(pre, name))
    assert guard.attempts == [{"call": f"socket.{name}", "target": target}]
    assert getattr(pre, name) is orig


class _ReadOnlyModule(types.ModuleType):
    def __setattr__(self, name, value):
        if name == "gethostbyname":
            raise AttributeError("read-only")
        super().__setattr__(name, value)


def test_read_only_module_attribute_does_not_break_enter(monkeypatch):
    ro = _ReadOnlyModule("fyq1167_readonly")
    ro.__dict__["gethostbyname"] = socket.gethostbyname
    orig = ro.gethostbyname
    monkeypatch.setitem(sys.modules, "fyq1167_readonly", ro)
    with bench.NoNetworkGuard() as guard:
        assert socket.gethostbyname is not orig, "guard missing: hooks not installed"
        assert ro.gethostbyname is orig
    assert guard.unhooked == ["fyq1167_readonly"]
    assert ro.gethostbyname is orig
    assert _restored()


def test_read_only_module_is_named_in_the_limits(tmp_path, monkeypatch):
    ro = _ReadOnlyModule("fyq1167_readonly")
    ro.__dict__["gethostbyname"] = socket.gethostbyname
    monkeypatch.setitem(sys.modules, "fyq1167_readonly", ro)
    monkeypatch.setitem(bench.ENGINES, "faster-whisper", lambda audio: "a b c")
    out = tmp_path / "out.jsonl"

    rc = bench.main(["--manifest", _manifest(tmp_path), "--engine", "faster-whisper",
                     "--out", str(out), "--no-network"])

    assert rc == 0
    limits = json.loads(out.read_text(encoding="utf-8").splitlines()[-1])["no_network"]["limits"]
    assert any("fyq1167_readonly" in text for text in limits)
