"""fyq321 (triage r53 T-9010.6, T-9010.8, T-9010.10): harness guards.

T-9010.6: a hook-enforced Claude Code spawn with no hook command used to write empty
hooks and still report enforcement 'hook'. It now refuses the spawn.
T-9010.8: the managed-settings path was read from ProgramFiles at import time. It is
resolved when the inventory is taken.
T-9010.10: PiSessions.locate refuses a ref that is not a plain name before it reaches
pi's transcript lookup, as ClaudeCodeSessions.locate does.
"""

import os
import sys

import pytest

from archeus.harnesses import base, sources
from archeus.harnesses import sessions as sess
from archeus.harnesses.claude_code import adapter as cc
from archeus.core.domain import ids


def _spec(tmp_path, **kw):
    home = str(tmp_path / 'account-home')
    os.makedirs(home, exist_ok=True)
    kw.setdefault('account', base.AccountRef('claude_code:test', home))
    kw.setdefault('task_contract', {'action_classes': [], 'estimate': 3})
    kw.setdefault('prompt', 'p')
    return base.ExecutionSpec(execution_id=ids.new_id('execution'),
                              workdir=str(tmp_path), **kw)


def test_claude_code_spawn_without_hook_command_is_refused(tmp_path):
    a = cc.ClaudeCodeAdapter(exe='claude')
    with pytest.raises(base.SpawnFailed):
        a._settings(_spec(tmp_path, hook_settings=None))


def test_managed_path_is_resolved_at_call_time(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.delenv('ProgramW6432', raising=False)
    monkeypatch.setenv('ProgramFiles', str(tmp_path / 'PF-new'))
    assert sources.managed_path() == os.path.join(
        str(tmp_path / 'PF-new'), 'ClaudeCode', 'managed-settings.json')


def test_pi_locate_refuses_a_path_ref(tmp_path, monkeypatch):
    from claude_sessions import pi
    monkeypatch.setattr(pi, 'transcript_path',
                        lambda folder, ref: os.path.join(folder, ref))
    home = str(tmp_path / 'pi-home')
    assert sess.PiSessions().locate('../../x', home, str(tmp_path)) is None


def test_pi_locate_refuses_a_transcript_outside_its_folder(tmp_path, monkeypatch):
    from claude_sessions import pi
    outside = tmp_path / 'elsewhere.jsonl'
    outside.write_text('', encoding='utf-8')
    monkeypatch.setattr(pi, 'transcript_path', lambda folder, ref: str(outside))
    home = str(tmp_path / 'pi-home')
    assert sess.PiSessions().locate('abc', home, str(tmp_path)) is None
