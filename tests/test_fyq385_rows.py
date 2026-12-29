"""T-2318 triage rows F1, F3, F4, F5, F6, F7, F10a, F10b, F11a (branch pv20-fyq385).

Every probe is faked: no claude process is started, nothing outside tmp_path is written,
no sitemap or endpoint is reached.
"""

import importlib.util
import json
import os
import types

import pytest

from claude_sessions import outputstyles, recall, worklog

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_MD = ('# Project\n\n## Context\n'
       + 'Padding fact line that keeps the compression length floor satisfied.\n' * 3
       + '\n## Stack\nPython, FYQ385-MARK.\n')


def _result(text, **extra):
    return json.dumps(dict({'type': 'result', 'result': text}, **extra)) + '\n'


class _Lines:
    def __init__(self, lines):
        self._lines = list(lines)

    def readline(self):
        return self._lines.pop(0) if self._lines else ''


def _scaffold(monkeypatch, tmp_path, out_lines, *, rc=0, err_lines=(), linger=False,
              group_kill=None):
    import subprocess as sp
    from claude_sessions import claude_md as cm, diffview, memory, quota, render, proc as proc_mod

    made = []

    class _Child:
        def __init__(self, argv, **kw):
            self.kw = kw
            self.killed = False
            self.returncode = None if linger else rc
            self.stdin = types.SimpleNamespace(write=lambda s: None, close=lambda: None)
            self.stdout = _Lines(out_lines)
            self.stderr = _Lines(err_lines)
            made.append(self)

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            if self.returncode is None:
                raise sp.TimeoutExpired('claude', timeout)
            return self.returncode

        def kill(self):
            self.killed = True
            if self.returncode is None:
                self.returncode = -9

    def default_group_kill(p, sig=15):
        p.kill()
    monkeypatch.setattr(proc_mod, 'kill_group', group_kill or default_group_kill)
    monkeypatch.setattr(cm, 'subprocess', types.SimpleNamespace(
        Popen=_Child, PIPE=-1, TimeoutExpired=sp.TimeoutExpired))
    monkeypatch.setattr(cm, 'get_claude_exe', lambda: 'claude')
    monkeypatch.setattr(quota, 'preflight', lambda argv, env: (None, None))
    monkeypatch.setattr(memory, 'extract_model', lambda: None)
    monkeypatch.setattr(cm, '_on_job_thread', lambda: True)
    monkeypatch.setattr(cm, 'text_input', lambda *a, **k: '')
    monkeypatch.setattr(diffview, 'confirm', lambda *a, **k: True)
    monkeypatch.setattr(render, 'render_frame', lambda frame: None)
    import time as real_time
    monkeypatch.setattr(cm, 'time', types.SimpleNamespace(
        time=real_time.time, monotonic=real_time.monotonic, sleep=lambda s: None))
    project = tmp_path / 'p'
    project.mkdir()
    return cm, project, made


# ── F1 a result flagged is_error, or any nonzero exit, is not kept as the CLAUDE.md ──

@pytest.mark.parametrize('rc', [0, 1])
def test_f1_result_flagged_is_error_falls_back_to_scaffold(monkeypatch, tmp_path, capsys, rc):
    cm, project, _ = _scaffold(monkeypatch, tmp_path, [_result(_MD, is_error=True)],
                               rc=rc, err_lines=['boom\n'])
    cm.ai_scaffold_claude_md(str(project), None)
    assert 'FYQ385-MARK' not in (project / 'CLAUDE.md').read_text(encoding='utf-8')
    assert 'AI analysis failed: boom' in capsys.readouterr().out


def test_f1_nonzero_exit_after_a_clean_result_is_not_kept(monkeypatch, tmp_path, capsys):
    cm, project, _ = _scaffold(monkeypatch, tmp_path, [_result(_MD)], rc=1,
                               err_lines=['crash\n'])
    cm.ai_scaffold_claude_md(str(project), None)
    assert 'FYQ385-MARK' not in (project / 'CLAUDE.md').read_text(encoding='utf-8')
    assert 'AI analysis failed: crash' in capsys.readouterr().out


# ── F6 the claude child leads its own session on POSIX, so the tree kill reaches it ──

def test_f6_claude_child_starts_a_new_session_off_windows(monkeypatch, tmp_path):
    cm, project, made = _scaffold(monkeypatch, tmp_path, [_result(_MD)])
    cm.ai_scaffold_claude_md(str(project), None)
    assert made[0].kw['start_new_session'] == (os.name != 'nt')


# ── F7 a child that ignores the group TERM is SIGKILLed after the bounded wait ──

def test_f7_child_ignoring_sigterm_is_sigkilled_after_the_bounded_wait(monkeypatch, tmp_path):
    cm, project, made = _scaffold(monkeypatch, tmp_path, [_result(_MD)], linger=True,
                                  group_kill=lambda p, sig=15: None)
    cm.ai_scaffold_claude_md(str(project), None)
    assert made[0].killed


# ── F3 a fold file whose rename or utime or read fails is still folded, not stranded ──

def _sidecar(tmp_path, monkeypatch):
    side = tmp_path / 'hits.log'
    side.write_text('lesson-x\n', encoding='utf-8')
    monkeypatch.setattr(recall, 'hits_log_path', lambda pp, pf: str(side))
    return [{'name': 'lesson-x', 'type': 'lesson', 'hits': 0}]


def test_f3_a_failed_utime_still_folds_the_renamed_sidecar(tmp_path, monkeypatch):
    entities = _sidecar(tmp_path, monkeypatch)

    def no_utime(path, *a, **kw):
        raise OSError('utime denied')
    monkeypatch.setattr(recall.os, 'utime', no_utime)
    mem = {'entities': entities, 'session_counter': 4}
    assert recall.fold_hits('p', 'f', mem) is True
    assert entities[0]['hits'] == 1


def test_f3_b_failed_read_leaves_a_sidecar_the_next_fold_collects(tmp_path, monkeypatch):
    entities = _sidecar(tmp_path, monkeypatch)
    real_open = open
    failed = []

    def flaky_open(path, *a, **kw):
        if '.fold.' in str(path) and not failed:
            failed.append(path)
            raise OSError('read failed')
        return real_open(path, *a, **kw)
    monkeypatch.setattr(recall, 'open', flaky_open, raising=False)
    mem = {'entities': entities, 'session_counter': 4}
    recall.fold_hits('p', 'f', mem)
    assert entities[0]['hits'] == 0
    assert recall.fold_hits('p', 'f', mem) is True
    assert entities[0]['hits'] == 1


# ── F4 the summary title is bounded before the per-character clean ──

def test_f4_summary_clean_receives_at_most_4000_characters(tmp_path, monkeypatch):
    t = tmp_path / 's.jsonl'
    t.write_text(json.dumps({'type': 'ai-title', 'title': 'x' * 200000}) + '\n', encoding='utf-8')
    seen = []
    real_clean = worklog.clean
    monkeypatch.setattr(worklog, 'clean', lambda s: seen.append(len(s)) or real_clean(s))
    summary, _files, _marks = worklog.summarize_transcript(str(t), str(tmp_path))
    assert max(seen) <= 4000
    assert len(summary) <= 120


# ── F5 a style the save cannot read is not overwritten ──

def test_f5_save_refuses_to_overwrite_a_style_it_cannot_read(tmp_path, monkeypatch):
    cfg = str(tmp_path / 'cfg')
    d = outputstyles._dirs(None, cfg)[0][1]
    os.makedirs(d)
    dest = os.path.join(d, 'mystyle.md')
    with open(dest, 'w', encoding='utf-8') as f:
        f.write('---\nname: mystyle\n---\n\nold body\n')
    real_parse = outputstyles._parse
    monkeypatch.setattr(outputstyles, '_parse',
                        lambda p: None if p == dest else real_parse(p))
    ok, _msg = outputstyles.save('mystyle', 'd', 'new body', None, cfg)
    assert ok is False
    with open(dest, encoding='utf-8') as f:
        assert f.read().endswith('old body\n')


# ── F11a the size refusal names the limit in characters ──

def test_f11a_size_refusal_names_the_limit_in_characters(tmp_path):
    cfg = str(tmp_path / 'cfg')
    d = outputstyles._dirs(None, cfg)[0][1]
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'bigstyle.md'), 'w', encoding='utf-8') as f:
        f.write('---\nname: bigstyle\n---\n\n' + 'word ' * (300 * 1024 // 5))
    ok, msg = outputstyles.save('bigstyle', 'd', 'new body', None, cfg)
    assert ok is False
    assert msg == 'bigstyle.md is larger than 256 KiB of text: edit it by hand'


# ── F10a / F10b tools/indexnow.py ──

def _indexnow():
    spec = importlib.util.spec_from_file_location(
        'tool_fyq385_indexnow', os.path.join(ROOT, 'tools', 'indexnow.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_f10a_own_urls_with_a_default_port_or_upper_case_host_are_kept(monkeypatch):
    mod = _indexnow()
    xml = ('<urlset><loc>https://claudectl.space:443/x</loc>'
           '<loc>https://CLAUDECTL.space/y</loc></urlset>')
    monkeypatch.setattr(mod, '_get', lambda url: xml)
    assert mod.urls_for('claudectl.space') == [
        'https://claudectl.space:443/x', 'https://CLAUDECTL.space/y']


def test_f10b_a_host_with_no_urls_is_a_failure_and_is_not_submitted(monkeypatch):
    mod = _indexnow()
    sent = []
    monkeypatch.setattr(mod, 'key_is_served', lambda host: True)
    monkeypatch.setattr(mod, 'urls_for', lambda host: [])
    monkeypatch.setattr(mod, 'submit', lambda host, urls: sent.append(host) or (200, ''))
    assert mod.main(['--submit']) == 1
    assert sent == []
