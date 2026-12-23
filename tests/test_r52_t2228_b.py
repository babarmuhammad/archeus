import io
import os
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from claude_sessions import codex, proc, sessions


def _threads_db(home, name='state_5.sqlite'):
    os.makedirs(home, exist_ok=True)
    cols = ', '.join(codex._COLS)
    con = sqlite3.connect(os.path.join(home, name))
    con.execute('CREATE TABLE threads (%s)' % cols)
    con.execute('INSERT INTO threads (%s) VALUES (%s)'
                % (cols, ', '.join(['?'] * len(codex._COLS))),
                ('s1', 'x.jsonl', 'C:\\work', 'hi', 'hi', 'gpt', 1, 'main', 0, 1000, 1000))
    con.commit()
    con.close()


class _FakeChild:
    def __init__(self):
        self.stdout = io.BytesIO(b'')
        self.returncode = 0

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0


def test_run_capped_never_hands_a_bare_name_to_popen(monkeypatch, tmp_path):
    bin_dir = tmp_path / 'bin'
    bin_dir.mkdir()
    cwd = tmp_path / 'checkout'
    cwd.mkdir()
    exe = 'probe-tool.exe' if proc.WINDOWS else 'probe-tool'
    for d in (bin_dir, cwd):
        (d / exe).write_bytes(b'')
        (d / exe).chmod(0o755)
    monkeypatch.setenv('PATH', str(bin_dir))
    seen = []

    def fake_popen(args, **kwargs):
        seen.append(args[0])
        return _FakeChild()

    monkeypatch.setattr(proc.subprocess, 'Popen', fake_popen)
    proc.run_capped(['probe-tool'], cwd=str(cwd), max_bytes=10, timeout=5)
    assert os.path.isabs(seen[0]), 'bare name reached Popen: %r' % seen[0]
    assert os.path.normcase(os.path.dirname(seen[0])) == os.path.normcase(str(bin_dir))


def test_codex_prompt_sits_behind_an_option_terminator():
    argv = codex.launch_argv('codex.exe', 'new', {'prompt': '-' + '-sandbox'}, '')
    assert '--' in argv, 'no option terminator before the prompt: %r' % (argv,)
    assert argv.index('--') < len(argv) - 1


def test_db_path_picks_the_highest_version_not_the_last_name(tmp_path):
    home = str(tmp_path / '.codex')
    os.makedirs(home)
    for name in ('state_5.sqlite', 'state_10.sqlite'):
        open(os.path.join(home, name), 'w').close()
    assert codex.db_path(home).endswith('state_10.sqlite')


def test_a_codex_home_with_uri_metacharacters_is_still_read(tmp_path):
    home = str(tmp_path / ('codex' + '#' + '100' + '%' + 'home'))
    _threads_db(home)
    assert [r['id'] for r in codex._rows(home)] == ['s1']


@pytest.mark.parametrize('sid', ['..' + '\\' + 'secret', '../secret'])
def test_load_name_refuses_a_session_id_that_is_not_plain(tmp_path, sid):
    proj = tmp_path / 'proj'
    proj.mkdir()
    (tmp_path / 'secret.name').write_text('LEAKED', encoding='utf-8')
    assert sessions.load_name(str(proj), sid) == ''
