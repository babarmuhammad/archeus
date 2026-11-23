"""Follow-ups from the round-52 owner answers (fyq234).

Q285: run_capped must refuse a .cmd/.bat shim whose arguments hold cmd.exe
metacharacters, as proc.run does, before Popen is reached. The metacharacter is
built from a code point so no literal shell operator sits in the source.
"""
import pytest

from claude_sessions import proc

AMP = chr(38)


@pytest.mark.xfail(strict=True, reason="fyq234 Q285: run_capped hands a .cmd shim with a cmd "
                                       "metacharacter to Popen; proc.run refuses it")
def test_run_capped_refuses_a_cmd_shim_with_metacharacters(monkeypatch):
    calls = []

    def popen(*a, **k):
        calls.append(a)
        raise AssertionError('Popen reached')

    monkeypatch.setattr(proc, '_resolve_program', lambda args, cwd: list(args))
    monkeypatch.setattr(proc.subprocess, 'Popen', popen)
    with pytest.raises(OSError):
        proc.run_capped(['shim.cmd', 'a' + AMP + 'b'], timeout=5, max_bytes=10)
    assert calls == []
