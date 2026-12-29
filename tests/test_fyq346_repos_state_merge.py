import os
import time

from claude_sessions import config as cfg
from claude_sessions import repos


def test_state_keeps_a_cache_key_another_writer_saved_while_git_ran(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, 'config_dir', str(tmp_path / 'cfg'))
    repo = tmp_path / 'repo'
    (repo / '.git').mkdir(parents=True)
    (repo / '.git' / 'index').write_bytes(b'x')
    other = os.path.normcase(os.path.abspath(str(tmp_path / 'other')))

    def fake_fields(r):
        c = repos._load_cache()
        c.setdefault('repos', {})[other] = {
            'dirty': 0, 'ahead': 0, 'behind': 0, 'head': 'h', 'at': time.time(), 'idx': 0}
        repos._save_cache(c)
        return {'dirty': 0, 'ahead': 0, 'behind': 0, 'head': 'abc'}

    monkeypatch.setattr(repos, '_fields', fake_fields)
    monkeypatch.setattr(repos, 'head_branch', lambda r: 'main')

    repos.state(str(repo))

    keys = set(repos._load_cache().get('repos', {}))
    assert os.path.normcase(os.path.abspath(str(repo))) in keys
    assert other in keys
