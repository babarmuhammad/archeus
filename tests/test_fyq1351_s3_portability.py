"""fyq1351: S3 rows of the Spark portability audit (T-9456 #2, #3, #5, #6, #7, #10) and
the ingest version-tag row (T-2684 F3, Q121): case folding only on case-insensitive file
systems, the replace lock released during the retry backoff, _TEMP from tempfile, import
edges kept for a file the running grammar cannot parse, a BOM before the rule frontmatter,
CLAUDE.md section split on newlines only, and an uppercase V before a date."""

import hashlib
import os
import subprocess
import sys

import pytest

from archeus.core.knowledge import ingest
from claude_sessions import config as _c
from claude_sessions import connections as conn
from claude_sessions import ctxaudit
from claude_sessions import denygen

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_a_capitalised_heavy_dir_is_not_flagged_on_a_case_sensitive_fs(tmp_path, monkeypatch):
    monkeypatch.setattr(denygen, '_case_insensitive_fs', lambda: False)
    (tmp_path / 'Vendor').mkdir()
    (tmp_path / 'Vendor' / 'lib.js').write_text('x', encoding='utf-8')
    assert denygen.scan_heavy(str(tmp_path)) == []


def test_a_capitalised_heavy_dir_is_flagged_on_a_case_insensitive_fs(tmp_path, monkeypatch):
    monkeypatch.setattr(denygen, '_case_insensitive_fs', lambda: True)
    (tmp_path / 'Node_Modules').mkdir()
    pats = [p for p, _ in denygen.scan_heavy(str(tmp_path))]
    assert 'Read(Node_Modules/**)' in pats


def test_the_replace_lock_is_released_while_write_atomic_backs_off(tmp_path, monkeypatch):
    target = tmp_path / 'a.json'
    target.write_text('old', encoding='utf-8')
    seen = []

    class _Clock:
        now = 0.0

        def monotonic(self):
            return self.now

        def sleep(self, s):
            seen.append(_c._REPLACE_LOCK.locked())
            self.now += s

    monkeypatch.setattr(_c, 'time', _Clock())
    real_replace = os.replace
    calls = []

    def replace(src, dst):
        calls.append(src)
        if len(calls) == 1:
            raise PermissionError(13, 'held by a reader')
        return real_replace(src, dst)

    monkeypatch.setattr(os, 'replace', replace)
    assert _c.write_atomic(str(target), 'new') is True
    assert seen == [False]
    assert target.read_text(encoding='utf-8') == 'new'


def test_temp_dir_is_the_os_temp_dir_on_windows_and_the_state_folder_on_posix(tmp_path):
    want = tmp_path / 'tmpdir'
    want.mkdir()
    env = dict(os.environ, TMPDIR=str(want), TEMP=str(tmp_path / 'other'), TMP=str(tmp_path / 'other'))
    if os.name != 'nt':
        env.update(HOME=str(tmp_path / 'home'), USERPROFILE=str(tmp_path / 'home'), XDG_STATE_HOME=str(tmp_path / 'state'))
        want = tmp_path / 'state' / 'archeus'
    out = subprocess.run(
        [sys.executable, '-c', 'from claude_sessions import config as c; print(c._TEMP)'],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=120,
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == str(want)


def test_a_file_the_running_grammar_cannot_parse_keeps_its_import_edges(tmp_path):
    (tmp_path / 'b.py').write_text('x = 1\n', encoding='utf-8')
    a = tmp_path / 'a.py'
    a.write_text('import b\nfrom . import b as bb\ndef broken(:\n', encoding='utf-8')
    pairs = conn._py_import_targets(str(tmp_path), [str(a), str(tmp_path / 'b.py')])
    assert ('file:a.py', 'file:b.py') in pairs


def test_a_bom_before_the_paths_frontmatter_keeps_the_rule_lazy(tmp_path):
    p = tmp_path / 'rule.md'
    p.write_bytes(b'\xef\xbb\xbf---\npaths:\n  - "src/**"\n---\nbody\n')
    assert ctxaudit._rule_is_lazy(ctxaudit._read(str(p))) is True


def test_a_form_feed_inside_a_claude_md_line_is_not_a_line_break(tmp_path):
    p = tmp_path / 'CLAUDE.md'
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write('# Top\nneedle line\x0c# Not a heading\n')
    assert ctxaudit._protect_section(str(p), 'needle line') is True
    with open(p, encoding='utf-8', newline='') as f:
        got = f.read()
    assert got == f'{_c._KEEP_START}\n# Top\nneedle line\x0c# Not a heading\n{_c._KEEP_END}\n'


class _Artifacts:
    def put(self, data):
        return hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize('name', ['release-V2024-01-31.md', 'V2024-01-31.md'])
def test_an_uppercase_version_v_before_a_date_is_not_the_meeting_date(monkeypatch, tmp_path, name):
    monkeypatch.setattr(ingest, 'artifacts', _Artifacts())
    p = tmp_path / name
    p.write_text('body\n', encoding='utf-8')
    with pytest.raises(ValueError):
        ingest.read_notes(str(p))
