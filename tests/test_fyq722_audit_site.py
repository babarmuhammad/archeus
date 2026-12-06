"""fyq722 (T-9406 F3, F4): the site audit must not pass a page it did not load,
and the built site it serves must stay on loopback."""
import importlib.util
import os
import subprocess
from types import SimpleNamespace

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def audit():
    spec = importlib.util.spec_from_file_location('audit_site', os.path.join(ROOT, 'tools', 'audit_site.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Page:
    def __init__(self, resp):
        self.resp = resp

    def goto(self, url, wait_until):
        return self.resp


def test_a_navigation_that_answers_nothing_is_a_finding(audit):
    problems = []
    assert audit._open(_Page(None), 'http://x/a', '/a', problems) is False
    assert problems and '/a' in problems[0]


def test_an_error_status_is_a_finding_and_a_good_one_is_not(audit):
    problems = []
    assert audit._open(_Page(SimpleNamespace(status=404)), 'http://x/a', '/a', problems) is False
    assert audit._open(_Page(SimpleNamespace(status=200)), 'http://x/a', '/a', []) is True


def test_next_start_is_bound_to_loopback(audit, tmp_path, monkeypatch):
    (tmp_path / '.next').mkdir()
    seen = {}

    class _Proc:
        def poll(self):
            return 1

    def _popen(args, **kw):
        seen['args'] = args
        return _Proc()

    monkeypatch.setattr(audit, 'WWW', str(tmp_path))
    monkeypatch.setattr(audit.shutil, 'which', lambda name: 'npx')
    monkeypatch.setattr(subprocess, 'Popen', _popen)
    audit._serve_www()
    assert seen['args'][seen['args'].index('-H') + 1] == '127.0.0.1'
