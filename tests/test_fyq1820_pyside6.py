"""The desktop window is PySide6 (LGPL): nothing that is shipped, run or current
documentation may still name the GPL binding it replaced."""
import io
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# built, so this file does not match itself
OLD = 'py' + 'qt6'

#: dated records, which keep what was true when they were written
DATED = ('CHANGELOG.md', 'docs/research/', 'docs/design/', 'docs/architecture/decisions/',
         'docs/architecture/p19-design-gate.md', 'docs/architecture/p20-design-gate.md',
         'docs/architecture/r13-design-review.md',
         # a phase plan whose rows quote the owner's earlier answers
         'docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md',
         # one measured run, naming what it was measured on
         'notes/qt-flicker.md')
#: reports which Qt bindings a host has installed; it never imports either
DETECTS = ('tools/v2_research/a0c_probe.py', 'tests/v2_research/test_a0c_probe.py')


def test_nothing_current_names_the_old_binding():
    files = subprocess.run(['git', 'ls-files'], cwd=ROOT, capture_output=True,
                           text=True, encoding='utf-8', check=True).stdout.splitlines()
    assert len(files) > 500
    bad = []
    for rel in files:
        if rel.startswith(DATED) or rel in DETECTS:
            continue
        try:
            with io.open(os.path.join(ROOT, rel), encoding='utf-8') as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        bad += ['%s:%d' % (rel, n) for n, line in enumerate(lines, 1) if OLD in line.lower()]
    assert not bad, '%d lines name the old binding:\n  %s' % (len(bad), '\n  '.join(bad))


def test_the_gui_extra_is_pyside6_alone():
    with io.open(os.path.join(ROOT, 'pyproject.toml'), encoding='utf-8') as f:
        lines = [ln for ln in f if ln.startswith('gui = ')]
    assert [ln.split('#')[0].strip() for ln in lines] == ['gui = ["PySide6"]']
