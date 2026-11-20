"""R52 probes for the second half of the Qwen review T-2242 (claude_sessions round 52).

One probe per finding that is real on this branch. A strict xfail marks a
behaviour the branch still gets wrong; the fix commit removes the marker.
Temp files only, no socket, no real account home, no real process.
"""

import os
import threading
import time

import pytest

from claude_sessions import proc as _proc
from claude_sessions import sessions, skills, skillscan, transcript, ui, usage, versions


@pytest.mark.xfail(strict=True, reason="a non-string default shows as an empty field, so ENTER saves ''")
def test_text_input_shows_a_non_string_default_as_text(monkeypatch):
    monkeypatch.setattr(ui, 'flush_input', lambda: None)
    monkeypatch.setattr(ui, 'wait_event', lambda: ('enter',))
    monkeypatch.setattr(ui.render, 'render_frame', lambda frame: None)
    assert ui.text_input('Model:', default=5) == '5'


@pytest.mark.xfail(strict=True, reason="GET then SET of extra-paths.txt drops the '#' comment line")
def test_extra_paths_get_then_set_keeps_the_comment_line(tmp_path):
    (tmp_path / 'extra-paths.txt').write_text('# my ' + 'note\nC:\\tools\n', encoding='utf-8')
    sessions.save_extra_paths(str(tmp_path), sessions.load_extra_paths(str(tmp_path)))
    assert '# my note' in (tmp_path / 'extra-paths.txt').read_text(encoding='utf-8')


@pytest.mark.xfail(strict=True, reason="a UTF-16 extra-paths.txt reads as empty, so a save overwrites it")
def test_extra_paths_save_refuses_to_overwrite_an_unreadable_file(tmp_path):
    p = tmp_path / 'extra-paths.txt'
    raw = b'\xff\xfe' + ('C:' + '\\' + 'tools\n').encode('utf-16-le')
    p.write_bytes(raw)
    assert sessions.save_extra_paths(str(tmp_path), ['D:\\other']) is False
    assert p.read_bytes() == raw


@pytest.mark.xfail(strict=True, reason="setRead/setUnit splice the raw account key into a CSS selector in app.js")
def test_account_instrument_read_does_not_splice_the_key_into_a_selector():
    app_js = os.path.join(os.path.dirname(ui.__file__), 'web', 'app.js')
    with open(app_js, encoding='utf-8') as f:
        js = f.read()
    # a login name holding a quote makes this selector a SyntaxError
    assert 'querySelector(`.iwrap[data-k="${key}"]' not in js


@pytest.mark.xfail(strict=True, reason="a failed restore after a failed install deletes the old copy kept in staged")
def test_install_skill_keeps_the_old_copy_when_the_restore_also_fails(tmp_path, monkeypatch):
    src = tmp_path / 'src' / 'demo'
    src.mkdir(parents=True)
    (src / 'SKILL.md').write_text('new', encoding='utf-8')
    root = tmp_path / 'root'
    (root / 'demo').mkdir(parents=True)
    (root / 'demo' / 'SKILL.md').write_text('old', encoding='utf-8')
    real_replace = os.replace
    calls = []

    def flaky(a, b):
        calls.append((a, b))
        if len(calls) >= 2:          # the install rename and the restore rename both fail
            raise OSError('held open')
        return real_replace(a, b)

    monkeypatch.setattr(os, 'replace', flaky)
    assert skills.install_skill(str(src), str(root)) == ''
    assert any(p.read_text(encoding='utf-8') == 'old' for p in root.rglob('SKILL.md'))


@pytest.mark.xfail(strict=True, reason="the UTF-16 reading is appended to the UTF-8 reading, so its line number counts the garbage")
def test_utf16_skill_finding_reports_its_own_line(tmp_path):
    text = 'line one\nline two\nzero\u200bwidth here\n'
    (tmp_path / 'SKILL.md').write_bytes(b'\xff\xfe' + text.encode('utf-16-le'))
    findings, _stats = skillscan.scan_bundle(str(tmp_path), [('SKILL.md', 'dest', 'skill')])
    hidden = [f for f in findings if f[2] == 'hidden characters']
    assert hidden and hidden[0][4] == 3


@pytest.mark.xfail(strict=True, reason="a BOM on the ref file leaves U+FEFF in front of the sha")
def test_clone_head_survives_a_byte_order_mark_on_the_ref_file(tmp_path):
    git = tmp_path / '.git'
    (git / 'refs' / 'heads').mkdir(parents=True)
    (git / 'HEAD').write_text('ref: refs/heads/main\n', encoding='utf-8')
    (git / 'refs' / 'heads' / 'main').write_bytes(b'\xef\xbb\xbf' + ('f' * 40 + '\n').encode())
    assert versions._clone_head(str(tmp_path)) == 'f' * 12


@pytest.mark.xfail(strict=True, reason="a non-string model in the cached stats makes metadata_lines raise TypeError")
def test_metadata_lines_survives_a_non_string_model_from_the_cache():
    stats = dict(sessions._EMPTY_STATS)
    stats['usage_by_model'] = {}
    stats['models'] = [5, 'claude-x']
    transcript.metadata_lines(stats, None, 'abc')


@pytest.mark.xfail(strict=True, reason="an infinite utilization is clamped to 100 and reads as a maxed-out window")
def test_infinite_utilization_is_not_reported_as_a_full_window():
    out = usage._extract_windows({'five_hour': {'utilization': float('inf')}})
    assert all(pct != 100.0 for _label, pct, _reset in out)


@pytest.mark.xfail(strict=True, reason="ESC waits about 10 s on two pipe readers that a surviving grandchild keeps open")
def test_cancel_child_returns_quickly_when_the_readers_stay_blocked(monkeypatch):
    monkeypatch.setattr(_proc, 'kill_tree', lambda p: None)

    class _Proc:
        def wait(self, timeout=None):
            return 0

    gate = threading.Event()
    readers = [threading.Thread(target=gate.wait, daemon=True) for _ in range(2)]
    for r in readers:
        r.start()
    t0 = time.monotonic()
    try:
        ui._cancel_child(_Proc(), *readers)
        elapsed = time.monotonic() - t0
    finally:
        gate.set()
    assert elapsed < 3
