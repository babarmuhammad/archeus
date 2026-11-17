"""R52 guard: every .py under archeus/, claude_sessions/ and tools/ compiles without a
SyntaxWarning or DeprecationWarning. An invalid escape sequence is a warning today and
an error in a later Python, so it is caught here, on 3.10, before the 3.12-3.14 jobs.
Sources are compiled from memory: nothing is written and no bytecode cache is made.
"""

import os
import pathlib
import time
import warnings

ROOT = pathlib.Path(__file__).resolve().parents[3]
TREES = ('archeus', 'claude_sessions', 'tools')


def _sources():
    for tree in TREES:
        for dirpath, dirnames, filenames in os.walk(ROOT / tree):
            dirnames[:] = [d for d in dirnames if d != '__pycache__']
            for name in filenames:
                if name.endswith('.py'):
                    yield os.path.join(dirpath, name)


def test_every_source_compiles_without_a_syntax_or_deprecation_warning():
    started, problems, count = time.perf_counter(), [], 0
    for path in _sources():
        count += 1
        with open(path, 'rb') as f:
            source = f.read()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter('always')
            compile(source, path, 'exec', dont_inherit=True)
        for w in caught:
            if issubclass(w.category, (SyntaxWarning, DeprecationWarning)):
                problems.append('%s:%s: %s: %s' % (os.path.relpath(path, ROOT), w.lineno,
                                                   w.category.__name__, w.message))
    assert count > 100, 'the walk found only %d sources' % count
    assert not problems, problems
    assert time.perf_counter() - started < 5
