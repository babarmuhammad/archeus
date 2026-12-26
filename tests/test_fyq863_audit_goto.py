import importlib.util
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location(
    'audit_site', os.path.join(ROOT, 'tools', 'audit_site.py'))
audit_site = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit_site)


class _RefusedPage:
    def goto(self, url, wait_until):
        raise RuntimeError('net::ERR_CONNECTION_REFUSED')


def test_a_refused_navigation_is_a_finding_not_a_crash():
    problems = []
    assert audit_site._open(_RefusedPage(), 'http://127.0.0.1:1/', 'home', problems) is False
    assert problems and 'home' in problems[0]
