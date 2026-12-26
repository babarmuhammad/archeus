"""T-1270: claude_sessions/workspace.py:456-523 at 6bbd3b44 (same current lines).

Selected probes, not measured coverage; closest test and missing composition:
475 MCP pending preserves evidence; test_workspace.py:255 tests documentation.
519 false save refuses success; :176 allows either None or dict.
461 corrupt incomplete refresh; :133 tests compute_status, not update failure.
502 unrelated op preserves prior baseline; :223 starts without a baseline.
508 tied timestamps latest op; :208 checks presence, not sequential ties.
489 merge excludes tool_count; :72 has no retained operation fields.
510 evaluation ordering; :72 asserts final freshness, not evaluated snapshot.
513 exact state partition; :234 tests score applicability only.
517 false/zero survive save; :72 exercises fresh success only.
521 stage faults stop later effects; :176 does not inject stage faults.
"""

import copy
from types import SimpleNamespace

import pytest

from claude_sessions import workspace as w
import os


@pytest.fixture
def refresh(monkeypatch, tmp_path):
    state = SimpleNamespace(
        manifest={'operations': {}, 'mcp': {'count': 4, 'servers': [{'name': 'old'}]}},
        live={'repo': {'head_sha': 'new'}, 'file_hashes': {'README.md': {'sha256': 'hash'}},
              'claude_md_files': [], 'sessions': {'analyzed_count': 3},
              'mcp_ready': False, 'mcp_live': []},
        checks=[], score=0, safe=False, calls=[], saved=[])
    monkeypatch.setattr(w, 'load_manifest', lambda *a: copy.deepcopy(state.manifest))
    monkeypatch.setattr(w, '_gather_live', lambda *a: state.live)
    monkeypatch.setattr(w, '_source_inputs', lambda m: {'seen_head': m['repo']['head_sha']})
    monkeypatch.setattr(w, '_now_iso', lambda: 'same-second')

    def evaluate(m, live):
        state.calls.append(('evaluate', copy.deepcopy(m)))
        return state.checks, state.score, state.safe

    def save(*args):
        state.saved.append(copy.deepcopy(args[1]))
        return True

    monkeypatch.setattr(w, '_evaluate', evaluate)
    monkeypatch.setattr(w, 'save_manifest', save)
    monkeypatch.setattr(w, '_c', SimpleNamespace(log=SimpleNamespace(
        exception=lambda msg: state.calls.append(('log', msg)))))
    state.run = lambda op='launch', **kw: w.update_manifest(
        str(tmp_path / 'repo'), str(tmp_path / 'project'), op, **kw)
    return state


def test_pending_mcp_keeps_prior_server_evidence(refresh):
    got = refresh.run()
    assert got['mcp'] == refresh.manifest['mcp'] == refresh.saved[0]['mcp']
    refresh.live['mcp_ready'] = True
    got = refresh.run()
    assert got['mcp'] == {'count': 0, 'servers': []}


def test_false_save_cannot_report_persisted_success(refresh, monkeypatch):
    attempts = []
    monkeypatch.setattr(w, 'save_manifest', lambda *a: attempts.append(a) or False)
    assert refresh.run() is None
    assert len(attempts) == 1


def test_corrupt_incomplete_refresh_stops_before_evaluate_and_save(refresh):
    refresh.manifest['_corrupt'] = True
    refresh.live = {'repo': {'head_sha': 'incomplete'}}
    assert refresh.run() is None
    assert refresh.saved == []
    assert [c[0] for c in refresh.calls] == ['log']
    assert refresh.manifest['_corrupt'] is True


def test_unrelated_op_preserves_existing_generation(refresh):
    old = {'head_at_gen': 'old', 'readme_hash': 'oldhash', 'sessions_at_gen': 1,
           'op': 'memory', 'last_run': 'before'}
    refresh.manifest['baseline'] = copy.deepcopy(old)
    refresh.manifest['operations']['memory'] = {'head_at_gen': 'old'}
    got = refresh.run('launch')
    assert got['baseline'] == old
    assert got['operations']['memory'] == {'head_at_gen': 'old'}
    assert 'head_at_gen' not in got['operations']['launch']


def test_same_second_latest_actual_baseline_wins(refresh):
    first = refresh.run('prune')
    refresh.manifest = first
    refresh.live['repo']['head_sha'] = 'second'
    got = refresh.run('memory')
    assert got['baseline'] == {'head_at_gen': 'second', 'readme_hash': 'hash',
                               'sessions_at_gen': 3, 'op': 'memory',
                               'last_run': 'same-second'}
    assert got['operations']['prune']['head_at_gen'] == 'new'


def test_operation_merge_drops_caller_tool_count_only(refresh):
    refresh.manifest['operations'] = {'launch': {'keep': 1, 'tool_count': 7},
                                       'memory': {'keep': 2}}
    got = refresh.run(tool_count=999, choice='continue')
    assert got['operations'] == {
        'launch': {'keep': 1, 'tool_count': 7, 'choice': 'continue', 'last_run': 'same-second'},
        'memory': {'keep': 2}}


def test_evaluation_sees_live_operation_and_baseline(refresh):
    refresh.run('memory', marker='ready')
    seen = refresh.calls[0][1]
    assert seen['repo'] == refresh.live['repo']
    assert seen['source_inputs'] == {'seen_head': 'new'}
    assert seen['operations']['memory']['marker'] == 'ready'
    assert seen['baseline']['op'] == 'memory'
    assert 'validation' not in seen
    assert len(refresh.saved) == 1


def test_validation_partitions_only_exact_states(refresh):
    refresh.checks = [{'name': n, 'state': state} for n, state in (
        ('stale-one', 'stale'), ('bad', 'invalid'), ('unknown', 'unknown'),
        ('fresh', 'fresh'), ('stale-two', 'stale'))]
    got = refresh.run()
    assert got['validation'] == {'checks': refresh.checks,
                                 'stale': ['stale-one', 'stale-two'], 'conflicts': ['bad']}


def test_false_safety_zero_score_persist_exactly(refresh):
    got = refresh.run()
    assert got['safe_to_launch'] is False and got['freshness_score'] == 0
    assert refresh.saved[0] == got
    assert got['generated_at'] == 'same-second'


@pytest.mark.parametrize('stage', ['_gather_live', '_evaluate', 'save_manifest'])
def test_stage_fault_logs_once_and_stops(refresh, monkeypatch, stage):
    def fail(*args):
        refresh.calls.append(('fault', stage))
        raise OSError('stage fault')

    monkeypatch.setattr(w, stage, fail)
    assert refresh.run() is None
    assert refresh.calls[-2:] == [('fault', stage), ('log', 'workspace manifest update failed')]
    assert refresh.saved == []
    assert sum(c[0] == 'evaluate' for c in refresh.calls) == int(stage == 'save_manifest')


PROJECT = 'project'


FOLDER = 'folder'


LIVE_SHA = 'sha-live-' + 'f' * 34


README_HASH = 'readme-hash'


def _live(**over):
    """A complete live snapshot as _gather_live would return it."""
    live = {
        'repo': {'head_sha': LIVE_SHA, 'head_short': LIVE_SHA[:7], 'branch': 'main'},
        'file_hashes': {'README.md': {'exists': True, 'sha256': README_HASH}},
        'claude_md_files': [],
        'sessions': {'analyzed_count': 3, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp_live': [],
        'mcp_ready': False,
        'claim_conflicts': None,
    }
    live.update(over)
    return live


def _stored(**over):
    """A manifest already on disk, as load_manifest would hand it over."""
    m = {
        'schema_version': w.SCHEMA_VERSION,
        'generated_at': 'old-generated',
        'project_path': '',
        'repo': {'head_sha': 'sha-old', 'head_short': 'sha-old', 'branch': 'main'},
        'source_inputs': [],
        'file_hashes': {},
        'claude_md_files': [],
        'sessions': {'analyzed_count': 0, 'first_ts': 0, 'last_ts': 0, 'range_days': 0},
        'mcp': {'count': 4, 'servers': [{'name': 'old-server', 'status': 'ready',
                                         'tool_count': 2, 'documented_at': 'old-stamp'}]},
        'operations': {},
        'baseline': {},
        'validation': {'checks': [], 'stale': [], 'conflicts': []},
        'freshness_score': 99,
        'safe_to_launch': True,
    }
    m.update(over)
    return m


class _Tripwire:
    """Any real subprocess start through the module is a test failure."""

    def __getattr__(self, name):
        raise AssertionError('update_manifest must not start a process (%s)' % name)


class Harness:
    """Recorder-backed seams for every call `update_manifest` makes in the slice."""

    def __init__(self, tmp_path):
        self.tmp_path = tmp_path
        self.project = os.path.join(str(tmp_path), PROJECT)
        self.folder = os.path.join(str(tmp_path), FOLDER)
        self.stored = _stored()
        self.live = _live()
        self.checks = []
        self.score = 0
        self.safe = False
        self.save_result = True
        self.fail = set()
        self.real_load = False
        self.clock = ['T-now', 'T-run', 'T-gen', 'T-4', 'T-5']
        self._clock_at = 0
        self.calls = []
        self.saved = []
        self.evaluations = []
        self.source_seen = []
        self.logs = []
        self._real_load = w.load_manifest

    # -- fixture plumbing --------------------------------------------------
    def install(self, monkeypatch):
        monkeypatch.setattr(w, 'load_manifest', self._load)
        monkeypatch.setattr(w, '_gather_live', self._gather)
        monkeypatch.setattr(w, '_source_inputs', self._sources)
        monkeypatch.setattr(w, '_evaluate', self._evaluate)
        monkeypatch.setattr(w, '_now_iso', self._now)
        monkeypatch.setattr(w, 'save_manifest', self._save)
        monkeypatch.setattr(w, '_c', type('C', (), {'log': self}))
        monkeypatch.setattr(w, 'subprocess', _Tripwire())
        return self

    def exception(self, msg, *args, **kw):
        self.calls.append(('log',))
        self.logs.append(msg)

    def set_clock(self, *values):
        self.clock = list(values)
        self._clock_at = 0

    def stage_names(self):
        return [c[0] if c[0] != 'raise' else 'raise:' + c[1] for c in self.calls]

    def count(self, name):
        return sum(1 for c in self.calls if c[0] == name)

    def _gate(self, name):
        self.calls.append((name,))
        if name in self.fail:
            self.calls.append(('raise', name))
            raise OSError('synthetic %s fault' % name)

    # -- the seams themselves ---------------------------------------------
    def _load(self, project_path, proj_folder=None):
        self._gate('load')
        if self.real_load:
            return self._real_load(project_path, proj_folder)
        return copy.deepcopy(self.stored)

    def _gather(self, project_path, proj_folder=None):
        self._gate('gather')
        return copy.deepcopy(self.live)

    def _sources(self, m):
        self._gate('source_inputs')
        self.source_seen.append(copy.deepcopy(m))
        return [{'type': 'synthetic', 'head': m['repo']['head_sha']}]

    def _evaluate(self, m, live):
        self._gate('evaluate')
        self.evaluations.append((copy.deepcopy(m), copy.deepcopy(live)))
        return copy.deepcopy(self.checks), self.score, self.safe

    def _now(self):
        self.calls.append(('now',))
        value = self.clock[min(self._clock_at, len(self.clock) - 1)]
        self._clock_at += 1
        return value

    def _save(self, project_path, m, proj_folder=None):
        self._gate('save')
        self.saved.append(copy.deepcopy(m))
        return self.save_result

    # -- driving it --------------------------------------------------------
    def run(self, op='launch', **data):
        return w.update_manifest(self.project, self.folder, op, **data)

    def disk(self):
        return sorted(os.listdir(str(self.tmp_path)))

    def put_raw_manifest(self, body):
        """Write the real manifest file load_manifest would find in project."""
        os.makedirs(self.project, exist_ok=True)
        path = os.path.join(self.project, w.MANIFEST_DIR, w.MANIFEST_NAME)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as handle:
            handle.write(body)
        return path


@pytest.fixture
def harness(monkeypatch, tmp_path):
    return Harness(tmp_path).install(monkeypatch)


def test_corrupt_manifest_with_incomplete_refresh_never_reaches_save(harness):
    """workspace.py:478-484 + 482 + the handler at 543-545.

    A corrupt file on disk plus a live snapshot that cannot cover every field
    must end in refusal: nothing saved, nothing evaluated, the bytes on disk
    still the corrupt ones the next reader has to notice."""
    path = harness.put_raw_manifest(b'{ "operations": broken')
    before = open(path, 'rb').read()
    harness.real_load = True
    harness.live = {'repo': {'head_sha': 'half-a-snapshot'}}   # incomplete refresh

    assert harness.run('scaffold') is None
    assert harness.count('evaluate') == 0 and harness.count('save') == 0
    assert harness.evaluations == [] and harness.saved == []
    assert harness.stage_names() == ['load', 'gather', 'log']
    assert harness.logs == ['workspace manifest update failed']
    assert harness.disk() == [PROJECT]                 # no folder, no temp file
    assert open(path, 'rb').read() == before           # sentinel still readable
    assert w.load_manifest(harness.project, None).get('_corrupt') is True


def test_pending_mcp_status_keeps_previous_server_evidence(harness):
    """workspace.py:496 — the guard, its else, and its `True` default."""
    prior = copy.deepcopy(harness.stored['mcp'])
    harness.live = _live(mcp_ready=False, mcp_live=[])         # status thread pending
    got = harness.run('launch')
    assert got['mcp'] == prior == harness.saved[0]['mcp'], 'zeroed a known snapshot'

    # control: once the status IS known the same lines replace it, stamp included
    harness.set_clock('T-doc', 'T-run', 'T-gen')
    harness.live = _live(mcp_ready=True, mcp_live=[
        {'name': 'srv', 'status': 'ready', 'tool_count': 3, 'documented': True},
        {'name': 'raw', 'status': 'down', 'tool_count': 0, 'documented': False}])
    got = harness.run('launch')
    assert got['mcp'] == {'count': 2, 'servers': [
        {'name': 'srv', 'status': 'ready', 'tool_count': 3, 'documented_at': 'T-doc'},
        {'name': 'raw', 'status': 'down', 'tool_count': 0, 'documented_at': ''}]}
    assert got['operations']['launch']['last_run'] == 'T-run'
    assert got['generated_at'] == 'T-gen', 'the three stamps share one clock read'

    # and a live snapshot that never says is treated as known: replaced with zero
    harness.live = {k: v for k, v in _live(mcp_live=[]).items() if k != 'mcp_ready'}
    assert harness.run('launch')['mcp'] == {'count': 0, 'servers': []}


def test_refused_save_is_not_reported_as_persisted_success(harness):
    """workspace.py:540-541 — the Boolean is honoured, so nothing may claim success."""
    harness.save_result = False
    assert harness.run('scaffold', choice='new') is None
    assert harness.count('save') == 1 and len(harness.saved) == 1
    assert harness.stage_names()[-1] == 'save', 'no stage runs after a refused save'
    assert harness.logs == []                     # refusal, not a crash
    assert harness.disk() == []                   # nothing written behind its back
    assert harness.saved[0]['safe_to_launch'] is False


def test_unrelated_operation_keeps_the_previous_generation_snapshot(harness):
    """workspace.py:523 — the guard that a non-baseline op must not enter."""
    prior = {'head_at_gen': 'sha-gen-1', 'readme_hash': 'hash-gen-1',
             'sessions_at_gen': 1, 'op': 'memory', 'last_run': 'gen-1'}
    memory_rec = {'last_run': 'gen-1', 'head_at_gen': 'sha-gen-1',
                  'readme_hash': 'hash-gen-1', 'sessions_at_gen': 1}
    harness.stored = _stored(baseline=copy.deepcopy(prior),
                             operations={'memory': dict(memory_rec)})
    harness.set_clock('T-run')

    got = harness.run('launch', choice='resume')

    assert got['baseline'] == prior
    assert got['operations']['memory'] == memory_rec
    assert got['operations']['launch'] == {'last_run': 'T-run', 'choice': 'resume'}
    assert harness.saved[0]['baseline'] == prior


def test_tied_second_baseline_follows_the_latest_actual_operation(harness):
    """workspace.py:523-529 — 'memory' sits BEFORE 'prune' in _BASELINE_OPS, so a
    second-resolution tie resolved by the historical name list would credit the
    earlier op and leave the score measured against the wrong generation."""
    assert w._BASELINE_OPS.index('memory') < w._BASELINE_OPS.index('prune')
    second_sha = 'sha-second-' + 'e' * 29
    harness.set_clock('same-second')
    first = harness.run('memory')
    assert first['baseline'] == {'head_at_gen': LIVE_SHA, 'readme_hash': README_HASH,
                                 'sessions_at_gen': 3, 'op': 'memory',
                                 'last_run': 'same-second'}
    harness.stored = first                        # the file as just written
    harness.live = _live(repo={'head_sha': second_sha,
                               'head_short': 'sha-seco', 'branch': 'main'})

    got = harness.run('prune')
    assert got['baseline']['op'] == 'prune', 'tie went to the historical name list'
    assert got['baseline']['head_at_gen'] == second_sha
    assert got['operations']['memory']['head_at_gen'] == LIVE_SHA
    assert got['operations']['prune']['head_at_gen'] == second_sha
    assert harness.saved[-1]['baseline'] == got['baseline']


def test_caller_tool_count_is_dropped_and_other_records_survive(harness):
    """workspace.py:510 — the whole filter is `if k != 'tool_count'`."""
    harness.stored = _stored(operations={
        'launch': {'keep': 1, 'tool_count': 7, 'last_run': 'earlier'},
        'memory': {'keep': 2}})
    memory_before = harness.stored['operations']['memory']
    harness.set_clock('T-run')

    got = harness.run('launch', tool_count=999, choice='new')

    assert got['operations']['launch'] == {'keep': 1, 'tool_count': 7,
                                           'last_run': 'T-run', 'choice': 'new'}
    assert got['operations']['memory'] == memory_before
    assert harness.saved[0]['operations'] == got['operations']


def test_stale_and_conflict_lists_partition_exact_check_states(harness):
    """workspace.py:532-536 — two comprehensions keyed on ==, not membership."""
    harness.checks = [{'name': 'a', 'state': 'stale'},
                      {'name': 'b', 'state': 'invalid'},
                      {'name': 'c', 'state': 'unknown'},
                      {'name': 'd', 'state': 'fresh'},
                      {'name': 'e', 'state': 'stale-ish'},
                      {'name': 'f', 'state': 'INVALID'},
                      {'name': 'g', 'state': 'n/a'},
                      {'name': 'h', 'state': 'stale'}]
    harness.score, harness.safe = 12, False

    got = harness.run('scaffold')

    assert got['validation']['stale'] == ['a', 'h']
    assert got['validation']['conflicts'] == ['b']
    assert got['validation']['checks'] == harness.checks
    assert not set(got['validation']['stale']) & set(got['validation']['conflicts'])
    assert harness.saved[0]['validation'] == got['validation']
    assert harness.saved[0]['freshness_score'] == 12
    assert harness.saved[0]['safe_to_launch'] is False


def test_false_safety_and_zero_score_survive_to_disk_and_return(harness):
    """workspace.py:537-538 — no `or True` / `or 0` fallback may dress failure up."""
    harness.stored = _stored(safe_to_launch=True, freshness_score=99)
    harness.checks = [{'name': 'repo', 'state': 'invalid'}]
    harness.score, harness.safe = 0, False

    got = harness.run('launch')

    assert got['safe_to_launch'] is False
    assert got['freshness_score'] == 0 and type(got['freshness_score']) is int
    assert harness.saved[0]['safe_to_launch'] is False
    assert harness.saved[0]['freshness_score'] == 0
    assert harness.saved[0] == got
    assert got['generated_at'] == 'T-gen'


@pytest.mark.parametrize('stage', ['load', 'gather', 'source_inputs', 'evaluate', 'save'])
def test_a_failing_stage_returns_none_logs_once_and_stops(harness, stage):
    """workspace.py:477 + 543-545 — one handler, one log, no half-written state."""
    harness.fail = {stage}
    reached_after = {'load': ['gather', 'source_inputs', 'evaluate', 'save'],
                     'gather': ['source_inputs', 'evaluate', 'save'],
                     'source_inputs': ['evaluate', 'save'],
                     'evaluate': ['save'],
                     'save': []}[stage]

    assert harness.run('scaffold', choice='new') is None
    names = harness.stage_names()
    assert names[names.index('raise:' + stage) + 1:] == ['log']
    for later in reached_after:
        assert harness.count(later) == 0, '%s ran after %s failed' % (later, stage)
    assert harness.saved == [], 'a fault may never leave a persisted manifest'
    assert harness.evaluations == [] or stage == 'save'
    assert harness.logs == ['workspace manifest update failed']
    assert harness.disk() == []


def test_no_fault_writes_anything_behind_the_seams_back(harness):
    """The recorder seams prove the slice itself performs no disk or process I/O."""
    harness.checks = [{'name': 'repo', 'state': 'stale'}]
    harness.score, harness.safe = 40, True

    got = harness.run('memory', tool_count=5, note='hello')

    assert got is not None and harness.count('save') == 1
    assert harness.disk() == [], 'update_manifest reached the file system itself'
