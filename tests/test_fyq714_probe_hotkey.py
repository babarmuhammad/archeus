import ctypes
import importlib.util
import pathlib

_path = pathlib.Path(__file__).resolve().parents[1] / 'tools' / 'probe_hotkey.py'
_spec = importlib.util.spec_from_file_location('probe_hotkey', _path)
probe = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(probe)


def test_a_probe_bug_is_not_reported_as_an_os_answer(monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError('wrong argtypes')

    monkeypatch.setattr(ctypes, 'WinDLL', broken, raising=False)
    answer = probe.foreground_elevation()
    assert answer.startswith('unknown (')
    assert 'RuntimeError' in answer
