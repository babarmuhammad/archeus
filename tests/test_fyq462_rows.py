import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.core import memory_export
from claude_sessions import memory


def test_a_failed_bg_spawn_does_not_hold_the_cooldown(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setattr(memory, 'scan_lock_status', lambda p: None)
    memory._bg_spawned.clear()

    def refuse(args, **kw):
        raise OSError('spawn refused')
    monkeypatch.setattr(subprocess, 'Popen', refuse)
    assert memory.spawn_background_worker(str(tmp_path), '') is None

    worker = object()
    monkeypatch.setattr(subprocess, 'Popen', lambda args, **kw: worker)
    assert memory.spawn_background_worker(str(tmp_path), '') is worker


def test_export_write_syncs_the_file_before_the_rename(monkeypatch, tmp_path):
    events = []
    real_replace = os.replace
    monkeypatch.setattr(memory_export.os, 'fsync', lambda fd: events.append('fsync'))
    monkeypatch.setattr(memory_export.os, 'replace',
                        lambda a, b: (events.append('replace'), real_replace(a, b)))
    target = tmp_path / 'out' / 'memory.md'
    memory_export._write(str(target), 'body\n')
    assert events == ['fsync', 'replace']
    assert target.read_text(encoding='utf-8') == 'body\n'
