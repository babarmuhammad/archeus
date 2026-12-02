"""Triage r59 MEDIUM groups G106, G129, G131 (fyq482)."""

import importlib.util
import os
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, *rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_gen_plugin_keeps_frontmatter_first_when_template_has_bom(monkeypatch, tmp_path):
    gen = _load('gen_plugin_fyq482', ('tools', 'gen_plugin.py'))
    src = tmp_path / 'skills_templates'
    (src / 'demo').mkdir(parents=True)
    (src / 'demo' / 'SKILL.md').write_bytes(
        b'\xef\xbb\xbf---\r\nname: demo\r\n---\r\nbody\r\n')
    monkeypatch.setattr(gen, 'SRC', str(src))
    text = gen._wanted()[os.path.join('demo', 'SKILL.md')]
    assert text.startswith('---\n')


def test_audit_site_reports_a_page_that_answers_404(monkeypatch):
    audit = _load('audit_site_fyq482', ('tools', 'audit_site.py'))

    class Page:
        def goto(self, url, wait_until=None):
            return SimpleNamespace(status=404)

        def evaluate(self, js):
            return {'scrollWidth': 1, 'innerWidth': 1, 'items': [], 'probed': 0}
    problems = []
    audit._walk(Page(), 'http://x', ['/missing/'], 'docs', problems)
    assert any('404' in p for p in problems), problems
