"""T-1879 · probes for claude_sessions/lessons.py: extraction, storage and injection.

Passing probes pin edge behaviour that is correct today. Strict xfails each name a
source defect (file:line in the reason):
 1. lessons.py:142   float() accepts NaN and inf, so a NaN confidence is stored.
 2. lessons.py:149   files entries are capped in count but not in length.
 3. lessons.py:181   a re-scanned sid that does not merge reuses lesson:<sid>:<i>.
 4. lessons.py:239   a non-int session_counter in the store crashes the scan.
 5. lessons.py:241   a non-dict lessons_scanned in the store crashes the scan.
 6. lessons.py:281   review_screen writes lesson name and summary raw to the terminal.
 7. recall.py:267    recall injects approved lesson text without redaction.

Seams faked: memory._claude_json (model), config.load_settings, events.record,
conventions.sync_to_global, memory charge/progress/load/save, jsonstore file
reads, render.render_frame and ui.wait_event (terminal), harnesses.instructions_files.
Every path is under tmp_path.
"""

import builtins
import json
import math
import os

import pytest

from claude_sessions import (claude_md, config, conventions, events, harnesses,
                             jsonstore, lessons, memory, recall, render, ui)

NOW = '2026-11-14T00:00:00+00:00'
TOKEN = 'sk-ant-api03-' + 'A' * 24
ESC = '\x1b'


@pytest.fixture(autouse=True)
def _isolated(monkeypatch):
    def no_model(*a, **k):
        raise RuntimeError('model call not expected')
    monkeypatch.setattr(memory, '_claude_json', no_model)
    monkeypatch.setattr(config, 'load_settings', lambda: {})
    monkeypatch.setattr(events, 'record', lambda *a, **k: None)
    monkeypatch.setattr(conventions, 'sync_to_global', lambda: None)
    monkeypatch.setattr(memory, 'charge', lambda mem: None)
    monkeypatch.setattr(memory, '_report_progress', lambda *a, **k: None)
    monkeypatch.setattr(memory, '_iso', lambda: NOW)
    monkeypatch.setattr(jsonstore, 'last_corruption', {})
    monkeypatch.setattr(jsonstore, 'unreadable', set())


def _dirs(tmp_path):
    project = tmp_path / 'proj'
    folder = tmp_path / 'folder'
    project.mkdir()
    folder.mkdir()
    return str(project), str(folder)


def _graph(project, folder):
    return os.path.join(memory._mem_dirs(project, folder)[0], memory.GRAPH_NAME)


def _item(title='Keep', **over):
    item = {'title': title, 'summary': 'usage fetch needs retry-after',
            'kind': 'decision', 'confidence': 0.7, 'files': []}
    item.update(over)
    return item


def _lesson(name='Keep', summary='usage fetch needs retry-after', **over):
    ent = {'id': 'lesson:s:0', 'name': name, 'type': 'lesson', 'summary': summary,
           'kind': 'decision', 'confidence': 0.7, 'status': 'approved', 'sid': 's',
           'sids': ['s'], 'last_used': 0, 'repo': '', 'module': '(project)',
           'source_files': [], 'rank': 0}
    ent.update(over)
    return ent


def _model(monkeypatch, payload):
    monkeypatch.setattr(lessons, '_transcript_tail', lambda proj, sid: 'USER: hi')
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: payload)


def _extract(monkeypatch, payload):
    _model(monkeypatch, payload)
    return lessons.extract_lessons('/proj', '/folder', 'abcdef1234')


# ── extraction (passing) ─────────────────────────────────────

@pytest.mark.parametrize('payload', ['text', [1, 2], None, 3])
def test_non_dict_model_payload_yields_no_lessons(monkeypatch, payload):
    assert _extract(monkeypatch, payload) == []


def test_non_dict_and_untitled_entries_are_skipped(monkeypatch):
    payload = {'lessons': ['x', None, 3, {'title': '', 'summary': 's', 'kind': 'decision',
                                          'confidence': 0.9}, _item('Real')]}
    out = _extract(monkeypatch, payload)
    assert [l['title'] for l in out] == ['Real']


def test_unknown_or_missing_kind_becomes_decision(monkeypatch):
    out = _extract(monkeypatch, {'lessons': [_item('A', kind='bogus'),
                                             _item('B', kind=None)]})
    assert [l['kind'] for l in out] == ['decision', 'decision']


@pytest.mark.parametrize('raw, want', [
    ('0.9', 0.9), ('high', 0.5), ([0.9], 0.5), ({'v': 1}, 0.5), (None, 0.5),
])
def test_confidence_coercion_never_raises(monkeypatch, raw, want):
    out = _extract(monkeypatch, {'lessons': [_item(confidence=raw)]})
    assert out[0]['confidence'] == want


def test_bool_confidence_is_stored_as_a_float(monkeypatch):
    out = _extract(monkeypatch, {'lessons': [_item(confidence=True)]})
    assert isinstance(out[0]['confidence'], float)


def test_caps_on_count_title_summary_and_file_count(monkeypatch):
    items = [_item('T' * 500, summary='x' * 1000, files=[f'f{i}' for i in range(9)])
             for _ in range(12)]
    out = _extract(monkeypatch, {'lessons': items})
    assert len(out) == lessons.MAX_LESSONS
    assert len(out[0]['title']) == 80
    assert len(out[0]['summary']) == 300
    assert out[0]['files'] == ['f0', 'f1', 'f2', 'f3']


# ── confidence and file defects (xfail) ──────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "lessons.py:142 float() accepts NaN and inf from the model, so a NaN "
    "confidence is stored; NaN is unorderable and not valid JSON"))
def test_nan_confidence_is_not_stored(monkeypatch):
    out = _extract(monkeypatch, {'lessons': [_item(confidence=float('nan'))]})
    assert math.isfinite(out[0]['confidence'])


@pytest.mark.xfail(strict=True, reason=(
    "lessons.py:149 files are capped to 4 entries but each path is unbounded, "
    "while the title and summary are clipped; 512 is the chosen bound"))
def test_file_path_length_is_bounded(monkeypatch):
    out = _extract(monkeypatch, {'lessons': [_item(files=['a' * 5000])]})
    assert len(out[0]['files'][0]) <= 512


# ── merge, duplicates and approval (passing unless marked) ───

def test_identical_lessons_in_one_scan_merge(monkeypatch):
    mem = {'entities': [], 'session_counter': 3}
    added = lessons.merge_lessons(mem, [
        {'title': 'Keep', 'summary': 'usage fetch needs retry', 'kind': 'decision',
         'confidence': 0.4, 'files': []},
        {'title': 'Keep', 'summary': 'usage fetch needs retry', 'kind': 'decision',
         'confidence': 0.6, 'files': []}], 's')
    assert added == 1
    assert len(mem['entities']) == 1


def test_near_duplicate_merges_and_keeps_higher_confidence():
    existing = _lesson(summary='usage fetch needs retry after header', status='pending',
                       confidence=0.5)
    mem = {'entities': [existing], 'session_counter': 4}
    added = lessons.merge_lessons(mem, [
        {'title': 'Keep', 'summary': 'usage fetch needs retry after header now',
         'kind': 'decision', 'confidence': 0.6, 'files': []}], 'newsid')
    assert added == 0
    assert existing['confidence'] == 0.6
    assert existing['sids'] == ['s', 'newsid']
    assert existing['last_used'] == 4


def test_disjoint_lessons_are_not_merged():
    mem = {'entities': [], 'session_counter': 0}
    added = lessons.merge_lessons(mem, [
        {'title': 'A', 'summary': 'usage fetch needs retry', 'kind': 'decision',
         'confidence': 0.4, 'files': []},
        {'title': 'B', 'summary': 'cache warmup runs on project open', 'kind': 'decision',
         'confidence': 0.4, 'files': []}], 's')
    assert added == 2


@pytest.mark.parametrize('conf, status', [(0.8, 'approved'), (0.79, 'pending')])
def test_autoapprove_threshold_is_inclusive(conf, status):
    mem = {'entities': [], 'session_counter': 0}
    lessons.merge_lessons(mem, [{'title': 'A', 'summary': 'x y z', 'kind': 'decision',
                                 'confidence': conf, 'files': []}], 's')
    assert mem['entities'][0]['status'] == status


def test_decay_keeps_age_equal_to_ttl_and_pinned_lessons():
    mem = {'session_counter': 10, 'entities': [
        _lesson('at-ttl', last_used=5),
        _lesson('past-ttl', last_used=4),
        _lesson('pinned', last_used=0, status='pinned'),
        {'id': 'x', 'type': 'agent', 'last_used': 0},
    ]}
    removed = lessons.apply_decay(mem, {'memory_lessons_ttl': 5})
    assert removed == 1
    assert [e['name'] for e in mem['entities'] if e.get('type') == 'lesson'] == [
        'at-ttl', 'pinned']


# ── duplicate ids (xfail) ────────────────────────────────────

@pytest.mark.xfail(strict=True, reason=(
    "lessons.py:181 a rescan of the same sid with a non-merging summary gives "
    "the new lesson the id lesson:<sid>:<i> already held, so approve and evict "
    "address only one of them"))
def test_rescanned_sid_gives_unique_lesson_ids():
    mem = {'entities': [], 'session_counter': 0}
    lessons.merge_lessons(mem, [{'title': 'A', 'summary': 'usage fetch needs retry',
                                 'kind': 'decision', 'confidence': 0.4, 'files': []}], 's')
    lessons.merge_lessons(mem, [{'title': 'B', 'summary': 'cache warmup runs on open',
                                 'kind': 'decision', 'confidence': 0.4, 'files': []}], 's')
    ids = [e['id'] for e in mem['entities']]
    assert len(set(ids)) == len(ids)


# ── store: non-dict data, BOM/CRLF, corrupt, unreadable ─────

def test_store_with_non_list_entities_and_non_dict_items_is_cleaned(tmp_path):
    project, folder = _dirs(tmp_path)
    path = _graph(project, folder)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'entities': ['oops', _lesson()]}, f)
    mem = memory.load_memory(project, folder)
    assert [e['name'] for e in mem['entities']] == ['Keep']


def test_store_with_non_list_entities_becomes_empty(tmp_path):
    project, folder = _dirs(tmp_path)
    path = _graph(project, folder)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'entities': 'nope'}, f)
    assert memory.load_memory(project, folder)['entities'] == []


def test_top_level_list_store_is_moved_aside_not_overwritten(tmp_path):
    project, folder = _dirs(tmp_path)
    path = _graph(project, folder)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('[1, 2]')
    assert memory.load_memory(project, folder)['entities'] == []
    moved = [n for n in os.listdir(os.path.dirname(path)) if '.corrupt-' in n]
    assert len(moved) == 1
    with open(os.path.join(os.path.dirname(path), moved[0]), encoding='utf-8') as f:
        assert f.read() == '[1, 2]'


def test_bom_and_crlf_store_loads_without_quarantine(tmp_path):
    project, folder = _dirs(tmp_path)
    path = _graph(project, folder)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    text = json.dumps({'entities': [_lesson()]}, indent=2).replace('\n', '\r\n')
    with open(path, 'wb') as f:
        f.write(b'\xef\xbb\xbf' + text.encode('utf-8'))
    mem = memory.load_memory(project, folder)
    assert [e['name'] for e in mem['entities']] == ['Keep']
    assert not [n for n in os.listdir(os.path.dirname(path)) if '.corrupt-' in n]


def test_corrupt_store_is_kept_aside_and_rewritten_cleanly(tmp_path):
    project, folder = _dirs(tmp_path)
    path = _graph(project, folder)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    original = b'{"entities": ['
    with open(path, 'wb') as f:
        f.write(original)
    mem = memory.load_memory(project, folder)
    mem['entities'].append(_lesson())
    assert memory.save_memory(project, folder, mem) is True
    with open(path, encoding='utf-8') as f:
        assert [e['name'] for e in json.load(f)['entities']] == ['Keep']
    moved = [n for n in os.listdir(os.path.dirname(path)) if '.corrupt-' in n]
    with open(os.path.join(os.path.dirname(path), moved[0]), 'rb') as f:
        assert f.read() == original


def test_unreadable_store_is_not_overwritten(tmp_path, monkeypatch):
    project, folder = _dirs(tmp_path)
    path = _graph(project, folder)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    original = json.dumps({'entities': [_lesson()]}).encode('utf-8')
    with open(path, 'wb') as f:
        f.write(original)
    target = os.path.abspath(path)

    def fake_open(p, *a, **k):
        if os.path.abspath(str(p)) == target:
            raise PermissionError('denied')
        return builtins.open(p, *a, **k)
    monkeypatch.setattr(jsonstore, 'open', fake_open, raising=False)

    mem = memory.load_memory(project, folder)
    mem['entities'].append(_lesson(name='New', id='lesson:s:1'))
    assert memory.save_memory(project, folder, mem) is False
    with open(path, 'rb') as f:
        assert f.read() == original


# ── scan with non-dict stored counters (xfail) ───────────────

def _scan(monkeypatch, mem, tmp_path):
    project, folder = _dirs(tmp_path)
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: mem)
    monkeypatch.setattr(memory, 'save_memory', lambda *a, **k: True)
    monkeypatch.setattr(lessons, 'extract_lessons', lambda *a: [])
    return lessons.scan_sessions(project, folder, ['abcdef12'])


@pytest.mark.xfail(strict=True, reason=(
    "lessons.py:239 session_counter is read from the store with no type check; "
    "a string makes `+ 1` raise TypeError and the whole scan dies"))
def test_string_session_counter_does_not_break_scan(monkeypatch, tmp_path):
    _scan(monkeypatch, {'entities': [], 'session_counter': '7'}, tmp_path)


@pytest.mark.xfail(strict=True, reason=(
    "lessons.py:241 lessons_scanned is written by key with no type check; a list "
    "in the store raises TypeError and the whole scan dies"))
def test_list_lessons_scanned_does_not_break_scan(monkeypatch, tmp_path):
    _scan(monkeypatch, {'entities': [], 'session_counter': 0, 'lessons_scanned': []},
          tmp_path)


# ── terminal (xfail) and injection (passing + xfail) ─────────

def _review_frames(monkeypatch, entity):
    frames = []
    mem = {'entities': [entity], 'session_counter': 0}
    monkeypatch.setattr(memory, 'load_memory', lambda p, f=None: mem)
    monkeypatch.setattr(render, 'render_frame', lambda lines: frames.append(list(lines)))
    monkeypatch.setattr(ui, 'wait_event', lambda: ('esc', None))
    lessons.review_screen('/proj', '/folder', 'proj')
    return frames


def test_review_screen_shows_plain_lesson_text(monkeypatch):
    frames = _review_frames(monkeypatch, _lesson(name='Retry rule', status='pending'))
    text = '\n'.join(frames[0])
    assert 'Retry rule' in text
    assert 'usage fetch needs retry-after' in text


@pytest.mark.xfail(strict=True, reason=(
    "lessons.py:281 review_screen puts lesson name and summary raw into the frame "
    "(also :284); render.clean exists for this, and the escape reaches the terminal"))
def test_review_screen_frame_has_no_escape_from_lesson_text(monkeypatch):
    frames = _review_frames(monkeypatch, _lesson(
        name='\x1b]0;owned\x07Retry', summary='\x1b[2Jcleared'))
    assert not any(ESC in line for line in frames[0])


def test_recall_context_includes_approved_lesson_name():
    entity = _lesson(summary='usage fetch needs retry-after')
    text = recall.render_context([(1.0, entity)], {'relations': []}, 600)[0]
    assert 'Keep' in text
    assert 'usage fetch needs retry-after' in text


def test_claude_md_digest_redacts_lesson_secret(tmp_path, monkeypatch):
    project = str(tmp_path / 'proj')
    os.makedirs(project)
    monkeypatch.setattr(harnesses, 'instructions_files', lambda: ['CLAUDE.md'])
    mem = {'entities': [_lesson(summary='use the key ' + TOKEN)],
           'relations': [], 'module_edges': []}
    claude_md.write_memory_block(project, memory.build_digest_micro(mem))
    with open(os.path.join(project, 'CLAUDE.md'), encoding='utf-8') as f:
        text = f.read()
    assert TOKEN not in text
    assert 'Keep' in text


@pytest.mark.xfail(strict=True, reason=(
    "recall.py:267 injects the approved lesson summary into the prompt's "
    "additionalContext with no redact(), so a token in a lesson reaches the model"))
def test_recall_injection_redacts_lesson_secret(monkeypatch):
    entity = _lesson(summary='use the key ' + TOKEN)
    text = recall.render_context([(1.0, entity)], {'relations': []}, 600)[0]
    assert TOKEN not in text


# ── CLAUDE.md markers (passing + xfail) ──────────────────────

@pytest.fixture
def md_project(tmp_path, monkeypatch):
    project = str(tmp_path / 'proj')
    os.makedirs(project)
    monkeypatch.setattr(harnesses, 'instructions_files', lambda: ['CLAUDE.md'])
    return project


def _block_text(project):
    with open(os.path.join(project, 'CLAUDE.md'), encoding='utf-8') as f:
        return f.read()


def _write_digest_with_name(project, name):
    mem = {'entities': [_lesson(name=name, summary='')], 'relations': [],
           'module_edges': []}
    claude_md.write_memory_block(project, memory.build_digest_micro(mem))


def test_marker_line_inside_lesson_name_is_quoted_and_block_stays_single(md_project):
    _write_digest_with_name(md_project, 'x\n' + config._MEMORY_END)
    text = _block_text(md_project)
    assert text.count(config._MEMORY_START) == 1
    assert claude_md.well_formed(text, config._MEMORY_START, config._MEMORY_END)


def test_newline_title_fence_does_not_duplicate_memory_block(md_project):
    _write_digest_with_name(md_project, 'x\n```')
    with open(os.path.join(md_project, 'CLAUDE.md'), 'a', encoding='utf-8') as f:
        f.write('\n```python\nprint(1)\n```\n')
    _write_digest_with_name(md_project, 'x\n```')
    assert _block_text(md_project).count(config._MEMORY_START) == 1
