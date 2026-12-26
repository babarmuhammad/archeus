"""fyq1666: rows of the Qwen review T-2814..T-2816 that were REAL on 5f77accda.

Each test fails on the base commit and passes after the fix.
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from archeus.cli.tui import client
from claude_sessions import agents as ag
from claude_sessions import claude_md as cm
from claude_sessions import config as c
from claude_sessions import outputstyles as ostyles


def test_two_bak_records_racing_keep_both_entries(tmp_path, monkeypatch):
    monkeypatch.setattr(c, 'exclude_created', lambda *a, **k: None)
    for n in ('a.bak', 'b.bak'):
        (tmp_path / n).write_text('x', encoding='utf-8')
    read = cm._sidecar_baks

    def slow_read(project_path):
        out = read(project_path)
        time.sleep(0.1)     # both writers read before either one writes
        return out
    monkeypatch.setattr(cm, '_sidecar_baks', slow_read)
    threads = [threading.Thread(target=cm._ignore_new_bak,
                                args=(str(tmp_path), str(tmp_path / n), False))
               for n in ('a.bak', 'b.bak')]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(read(str(tmp_path))) == ['a.bak', 'b.bak']


def test_a_recorded_bak_that_was_deleted_is_pruned_when_the_sidecar_is_written(tmp_path, monkeypatch):
    monkeypatch.setattr(c, 'exclude_created', lambda *a, **k: None)
    (tmp_path / '.claude').mkdir()
    (tmp_path / 'here.bak').write_text('x', encoding='utf-8')
    (tmp_path / 'new.bak').write_text('y', encoding='utf-8')
    (tmp_path / cm.BAK_SIDECAR).write_text(json.dumps({'baks': ['gone.bak', 'here.bak']}), encoding='utf-8')
    cm._ignore_new_bak(str(tmp_path), str(tmp_path / 'new.bak'), False)
    assert cm._sidecar_baks(str(tmp_path)) == ['here.bak', 'new.bak']


def test_a_path_with_a_line_break_does_not_stop_the_others_being_ignored(tmp_path):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    assert c.exclude_from_git(str(tmp_path), ['bad\nname.txt', 'ok.txt']) is True
    lines = (tmp_path / '.git' / 'info' / 'exclude').read_text(encoding='utf-8').splitlines()
    assert '/ok.txt' in lines
    assert not any('bad' in ln for ln in lines)


def test_an_exclude_failure_does_not_fail_the_agent_write(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError('git exploded')
    monkeypatch.setattr(c, 'exclude_created', boom)
    path = tmp_path / '.claude' / 'agents' / 'x.md'
    assert ag.write_agent(str(path), {'name': 'x', 'description': 'd'}, 'body',
                          project_path=str(tmp_path)) is True
    assert path.is_file()


def test_an_exclude_failure_does_not_fail_the_raw_agent_write(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError('git exploded')
    monkeypatch.setattr(c, 'exclude_created', boom)
    res = ag.write_agent_raw('---\nname: x\ndescription: d\n---\n\nbody\n', 'x',
                             scope='project', project_path=str(tmp_path))
    assert res['ok'] is True
    assert os.path.isfile(res['path'])


def test_a_hardlink_to_a_file_outside_the_styles_folder_is_refused(tmp_path):
    outside = tmp_path / 'outside.md'
    outside.write_text('---\nname: x\n---\nbody\n', encoding='utf-8')
    styles = tmp_path / 'styles'
    styles.mkdir()
    (styles / 'ok.md').write_text('---\nname: ok\n---\nbody\n', encoding='utf-8')
    link = styles / 'x.md'
    try:
        os.link(outside, link)
    except OSError as e:
        pytest.skip(f'hardlinks cannot be created here: {e}')
    assert ostyles._parse(str(styles / 'ok.md')) is not None
    row = ostyles._parse(str(link))
    assert row['unreadable'] and row['body'] == ''


def _events(monkeypatch, body):
    monkeypatch.setattr(client.Core, '_open',
                        lambda self, *a, **k: contextlib.nullcontext(io.BytesIO(body)))
    return list(client.Core(1, 'tok').events())


def test_a_truncated_stream_malformed_event_says_why(monkeypatch):
    out = _events(monkeypatch, b'id: 9\ndata: {"a":\n')
    assert out[-1]['event'] == client.MALFORMED
    assert 'ended' in out[-1]['reason']


def test_a_frame_with_bad_json_malformed_event_says_why(monkeypatch):
    out = _events(monkeypatch, b'data: {"a":\n\n')
    assert out[-1]['event'] == client.MALFORMED
    assert 'JSON' in out[-1]['reason']
