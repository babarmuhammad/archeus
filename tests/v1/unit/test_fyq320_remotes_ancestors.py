"""fyq320 (r53 triage T-9013 #3, T-9014 #4): two small guards.

  1 `local.py:1180` git_remotes takes an scp-style host as the text after the last `@`,
    so `evil.example:path@trusted.example` is read as trusted.example while git
    contacts evil.example. Git's own rule: the host is the text before the first colon.
  2 `staging.py:269` _ancestors recurses once per path component, so a path deeper than
    the interpreter limit raises RecursionError instead of walking the chain.
"""

import os

from archeus.node import local as L
from archeus.node import staging


def test_an_scp_remote_host_is_the_text_before_the_first_colon(monkeypatch, tmp_path):
    listing = 'origin\tevil.example:path@trusted.example (fetch)\n'
    monkeypatch.setattr(L.proc, 'git', lambda args, cwd, *a, **k: listing)
    assert L.LocalNode.git_remotes(str(tmp_path)) == {'origin': 'evil.example'}


def test_an_scp_remote_with_a_user_still_gives_its_host(monkeypatch, tmp_path):
    listing = 'up\tgit@github.com:u/r.git (fetch)\n'
    monkeypatch.setattr(L.proc, 'git', lambda args, cwd, *a, **k: listing)
    assert L.LocalNode.git_remotes(str(tmp_path)) == {'up': 'github.com'}


def test_ancestors_walks_a_path_deeper_than_the_recursion_limit(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(staging, '_entry', lambda path, *a, **k: seen.append(path))
    deep = os.path.abspath(os.path.join(str(tmp_path), *(['d'] * 1200)))
    staging._ancestors(deep)
    assert seen[-1] == deep
    assert os.path.dirname(seen[0]) == seen[0]
    assert len(seen) > 1200
    assert all(len(a) < len(b) for a, b in zip(seen, seen[1:]))
