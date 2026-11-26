"""Triage r54 (Qwen T-2284/T-2285/T-2283 rechecked on int32): the gaps left by the r53 fixes."""

import os

from archeus.core.verification import evidence


def test_a_workspace_link_out_of_the_workspace_does_not_make_a_program_inside(tmp_path, monkeypatch):
    """`scripts` resolving outside the workspace: the program is refused although its text is
    inside. realpath is faked because this host cannot create symlinks."""
    ws = tmp_path / 'ws'
    ws.mkdir()
    link = os.path.join(str(ws), 'scripts')
    outside = str(tmp_path / 'elsewhere')
    real = os.path.realpath

    def fake(p):
        n = os.path.normpath(p)
        return outside + n[len(link):] if n == link or n.startswith(link + os.sep) else real(p)

    monkeypatch.setattr(os.path, 'realpath', fake)
    assert evidence.argv_of('scripts/run.sh test', str(ws)) is None
