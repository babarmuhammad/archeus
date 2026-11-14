"""T-1882: gap probes for claude_sessions/review.py and claude_sessions/conventions.py
at worktree branch pv20-fxy3.

Review probes: the reply shapes a model can send (empty, prose, truncated, a bare
list, a wrapper holding no list, NaN, string, bool and null fields), diff bytes
(CRLF, binary, invalid UTF-8), and a base ref that must reach git as one argv word.

Conventions probes: corrupt and undecodable graph files that must be skipped and
never rewritten, and the real project scan over an unreadable account.

Strict xfails name the failing source line. Seams: subprocess.run and proc.which
(git), memory._claude_json (the claude call), config.load_settings,
memory.load_memory, memory.save_memory, gui.list_projects and
config.all_config_dirs are faked; every file lives under tmp_path.
"""

import math
import os
import types

import pytest

from claude_sessions import config, conventions, gui, memory, proc, review, store

RULE = 'always run the linter before committing anything'


def _f(summary='bug here', conf=90, **over):
    d = {'file': 'a.py', 'line': 3, 'severity': 'high', 'category': 'bug',
         'confidence': conf, 'summary': summary, 'detail': 'fix it'}
    d.update(over)
    return d


def _lesson(summary=RULE, status='approved', kind='preference', conf=0.9):
    return {'type': 'lesson', 'kind': kind, 'summary': summary,
            'status': status, 'confidence': conf}


class _Done:
    def __init__(self, stdout):
        self.stdout = stdout
        self.returncode = 0


@pytest.fixture
def git(monkeypatch):
    fake = types.SimpleNamespace(calls=[], out=b'')

    def run(args, **kw):
        fake.calls.append(list(args))
        raw = fake.out
        if kw.get('encoding'):
            raw = raw.decode(kw['encoding'], kw.get('errors') or 'strict')
        return _Done(raw)

    monkeypatch.setattr(proc, 'which', lambda name, avoid=None: name)
    monkeypatch.setattr(proc.subprocess, 'run', run)
    return fake


def _review(monkeypatch, tmp_path, git, reply, min_conf=None):
    git.out = b'+x = 1\n'
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(memory, 'load_memory', lambda *a, **k: {'entities': []})
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: reply)
    return review.run_review(str(tmp_path), silent=True, min_confidence=min_conf)


def _graphs(monkeypatch, per_project):
    graphs = [(k, {'entities': ents}, '/w/' + k, '/f/' + k)
              for k, ents in per_project]
    monkeypatch.setattr(conventions, '_iter_project_graphs', lambda: list(graphs))


def _by_text(rows, text):
    return next(r for r in rows if r['text'] == text)


# ── review: model replies ────────────────────────────────────

def test_empty_reply_text_gives_no_findings():
    assert review.parse_findings('') == []
    assert review.parse_findings(' \n\t ') == []


def test_prose_reply_gives_no_findings():
    assert review.parse_findings('Looks fine to me, nothing to report.') == []


def test_truncated_reply_gives_no_findings():
    assert review.parse_findings(
        '{"findings":[{"file":"a.py","severity":"high","confidence":90') == []


def test_bare_list_reply_is_taken_as_the_findings(monkeypatch, tmp_path, git):
    r = _review(monkeypatch, tmp_path, git, [_f()])
    assert [f['summary'] for f in r['findings']] == ['bug here']
    assert r['raw_count'] == 1


@pytest.mark.parametrize('reply', [{'findings': None}, {'findings': []}, {}])
def test_wrapper_without_a_list_gives_no_findings(monkeypatch, tmp_path, git, reply):
    r = _review(monkeypatch, tmp_path, git, reply)
    assert r['findings'] == [] and r['raw_count'] == 0 and r['empty'] is False


def test_nan_confidence_is_dropped_and_string_number_is_read(monkeypatch, tmp_path, git):
    r = _review(monkeypatch, tmp_path, git,
                [_f('nan one', conf=float('nan')), _f('str one', conf='95')])
    assert [f['summary'] for f in r['findings']] == ['str one']
    assert r['raw_count'] == 2


def test_bool_and_null_fields_do_not_crash_the_run(monkeypatch, tmp_path, git):
    r = _review(monkeypatch, tmp_path, git,
                [_f(conf=True, severity=True, file=None, line=float('nan'))])
    assert r['findings'] == [] and r['raw_count'] == 1
    assert review.render_lines(r)


# ── review: diff bytes and the git argv ──────────────────────

def test_crlf_diff_is_returned_unchanged(git, tmp_path):
    git.out = b'+a = 1\r\n+b = 2\r\n'
    assert review.get_diff(str(tmp_path)) == '+a = 1\r\n+b = 2\r\n'


def test_invalid_utf8_diff_decodes_without_raising(git, tmp_path):
    git.out = b'+ok \xff\xfe still here\n'
    d = review.get_diff(str(tmp_path))
    assert d.startswith('+ok ') and d.endswith('still here\n')


def test_binary_file_line_passes_through(git, tmp_path):
    line = 'Binary files a/logo.png and b/logo.png differ\n'
    git.out = line.encode()
    assert review.get_diff(str(tmp_path), staged=True) == line


def test_base_ref_reaches_git_as_one_argv_word(git, tmp_path):
    git.out = b'+x\n'
    review.get_diff(str(tmp_path), base='main; rm -r x')
    assert git.calls == [['git', 'diff', 'main; rm -r x...HEAD']]


# ── review: strict xfails ────────────────────────────────────

@pytest.mark.xfail(strict=True, raises=OverflowError,
                   reason="review.py:153 _conf catches TypeError and ValueError but not "
                          "OverflowError, so a JSON Infinity confidence raises from the "
                          "filter at review.py:197 and the whole review fails")
def test_infinite_confidence_is_dropped_not_raised(monkeypatch, tmp_path, git):
    r = _review(monkeypatch, tmp_path, git, [_f('inf one', conf=float('inf')), _f('keep', 90)])
    assert [f['summary'] for f in r['findings']] == ['keep']


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason="review.py:196 iterates the findings value without a list check, "
                          "so {\"findings\": 7} raises TypeError instead of giving no findings")
def test_findings_scalar_is_treated_as_no_findings(monkeypatch, tmp_path, git):
    r = _review(monkeypatch, tmp_path, git, {'findings': 7})
    assert r['findings'] == [] and r['raw_count'] == 0


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason="review.py:223 calls .strip() on the detail field with no type "
                          "check, so a non-string detail raises AttributeError in render_lines")
def test_non_string_detail_does_not_break_the_render(monkeypatch, tmp_path, git):
    result = {'findings': [_f(detail=5)], 'empty': False, 'raw_count': 1, 'min': 80}
    assert 'bug here' in '\n'.join(review.render_lines(result))


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="review.py:222 and review.py:225 print model summary and detail "
                          "raw, so an escape sequence in model text reaches the terminal; "
                          "render.clean exists and is not used here")
def test_model_text_escape_sequences_are_inert_in_the_render():
    result = {'findings': [_f(summary='bad\x1b[2Jtext')], 'empty': False,
              'raw_count': 1, 'min': 80}
    assert '\x1b[2J' not in '\n'.join(review.render_lines(result))


# ── conventions: graph files ─────────────────────────────────

def test_corrupt_graph_is_skipped_and_never_rewritten(tmp_path, monkeypatch):
    cfg = tmp_path / 'cfg'
    path = store.workfile(str(cfg / 'projects' / 'E1'), 'memory', 'graph.json')
    os.makedirs(os.path.dirname(path))
    with open(path, 'w', encoding='utf-8') as f:
        f.write('{"entities": [')
    monkeypatch.setattr(gui, 'list_projects', lambda: [])
    monkeypatch.setattr(config, 'all_config_dirs', lambda: [('default', str(cfg))])
    saved = []
    monkeypatch.setattr(memory, 'save_memory', lambda *a: saved.append(a) or True)
    assert list(conventions._iter_project_graphs()) == []
    assert conventions.pin_convention(RULE) == 0
    assert saved == []
    with open(path, encoding='utf-8') as f:
        assert f.read() == '{"entities": ['


def test_undecodable_graph_bytes_read_as_no_graph_and_stay_put(tmp_path):
    raw = b'\xff\xfe\x00{"entities": []}\x81'
    p = tmp_path / 'graph.json'
    p.write_bytes(raw)
    assert conventions._load_graph(str(p)) is None
    assert p.read_bytes() == raw


# ── conventions: scan and promotion ──────────────────────────

@pytest.mark.xfail(strict=True, raises=(TypeError, AttributeError),
                   reason="conventions.py:120-121 iterates entities with no type check: a "
                          "graph whose entities is a number (TypeError) or holds a non-dict "
                          "(AttributeError) aborts _candidates for every project")
@pytest.mark.parametrize('bad', [5, ['junk']])
def test_malformed_entities_do_not_abort_other_projects(monkeypatch, bad):
    _graphs(monkeypatch, [('bad', bad), ('p2', [_lesson()]), ('p3', [_lesson()])])
    assert _by_text(conventions._candidates(), RULE)['projects'] == 2


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason="conventions.py:203 calls .lower() through _tokens on the raw summary "
                          "with no str check, unlike _candidates at conventions.py:127, so "
                          "pin_convention raises on a numeric summary")
def test_pin_tolerates_a_non_string_summary(monkeypatch):
    _graphs(monkeypatch, [('p1', [{'type': 'lesson', 'kind': 'preference',
                                   'status': 'approved', 'summary': 42},
                                  _lesson()]),
                          ('p2', [_lesson()])])
    monkeypatch.setattr(memory, 'save_memory', lambda *a: True)
    assert conventions.pin_convention(RULE) == 2


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="conventions.py:98-99 _confidence accepts any float, so a NaN "
                          "confidence in one graph makes the cluster score NaN and the "
                          "ranking and JSON output unusable")
def test_nan_confidence_gives_a_finite_score(monkeypatch):
    _graphs(monkeypatch, [('p1', [_lesson(conf=float('nan'))]), ('p2', [_lesson()])])
    row = _by_text(conventions._candidates(), RULE)
    assert math.isfinite(row['score'])


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="conventions.py:220 joins the summary text without removing escape "
                          "characters, so an escape sequence lands in the global CLAUDE.md "
                          "block that every session reads")
def test_block_text_has_no_escape_characters(monkeypatch):
    _graphs(monkeypatch, [('p1', [_lesson('always run\x1b[2J the linter before committing anything')]),
                          ('p2', [_lesson()])])
    assert '\x1b' not in conventions.build_block()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason="conventions.py:220 keeps the convention end marker inside the block "
                          "body, so the next sync sees three markers and refuses to rewrite it")
def test_block_body_never_carries_the_block_end_marker(monkeypatch):
    _graphs(monkeypatch, [('p1', [_lesson(RULE + ' ' + config._CONV_END)]),
                          ('p2', [_lesson()])])
    assert config._CONV_END not in conventions.build_block()


@pytest.mark.xfail(strict=True, raises=PermissionError,
                   reason="conventions.py:69 lists each account's projects root with no "
                          "try, so one unreadable account aborts the scan of every other one")
def test_one_unreadable_account_does_not_hide_the_others(tmp_path, monkeypatch):
    cfg_a, cfg_b = tmp_path / 'a', tmp_path / 'b'
    root_a = store.projects_root(str(cfg_a))
    os.makedirs(root_a)
    good = store.workfile(str(cfg_b / 'projects' / 'E2'), 'memory', 'graph.json')
    os.makedirs(os.path.dirname(good))
    with open(good, 'w', encoding='utf-8') as f:
        f.write('{"entities": [{"type": "lesson", "summary": "x"}]}')
    real_listdir = os.listdir
    bad = os.path.normcase(os.path.abspath(root_a))

    def listdir(p='.'):
        if os.path.normcase(os.path.abspath(p)) == bad:
            raise PermissionError(13, 'access denied', p)
        return real_listdir(p)

    monkeypatch.setattr(gui, 'list_projects', lambda: [])
    monkeypatch.setattr(config, 'all_config_dirs',
                        lambda: [('a', str(cfg_a)), ('b', str(cfg_b))])
    monkeypatch.setattr(os, 'listdir', listdir)
    assert [k for k, *_ in conventions._iter_project_graphs()] == ['E2']
