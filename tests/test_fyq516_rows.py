"""fyq516: owner answers r59 (2026-12-02) for Q-09 to Q-24, one red test per defect."""

import io
import json
import os
import threading
import time
import types

import pytest


@pytest.fixture(autouse=True)
def _isolated_home(monkeypatch, tmp_path):
    monkeypatch.setenv('ARCHEUS_HOME', str(tmp_path / 'archeus-home'))
    monkeypatch.setenv('CLAUDE_CONFIG_DIR', str(tmp_path / 'default-claude'))


# ── Q-09 limit_hook latches only the owning account ──

def _latches(monkeypatch):
    from claude_sessions import quota, rotate
    latched = []
    monkeypatch.setattr(quota, 'note_limit',
                        lambda cfgdir=None, window=True, ttl=None: latched.append(cfgdir))
    monkeypatch.setattr(rotate, 'offer', lambda *a, **k: None)
    return latched


def test_a_transcript_outside_a_projects_folder_latches_no_account(monkeypatch, tmp_path):
    from claude_sessions import limit_hook
    latched = _latches(monkeypatch)
    limit_hook.handle({'cwd': str(tmp_path), 'session_id': 's1',
                       'transcript_path': str(tmp_path / 'loose.jsonl')})
    assert latched == []


def test_a_transcript_latches_the_account_whose_config_dir_holds_it(monkeypatch, tmp_path):
    from claude_sessions import limit_hook
    latched = _latches(monkeypatch)
    owner = tmp_path / 'acct-two'
    limit_hook.handle({'cwd': str(tmp_path), 'session_id': 's1',
                       'transcript_path': str(owner / 'projects' / 'p' / 's1.jsonl')})
    assert [os.path.normcase(os.path.normpath(p)) for p in latched] == [
        os.path.normcase(os.path.normpath(str(owner)))]


# ── Q-10 loops.stop: unknown pid refused unless the explicit second action ──

def _loop_row(**extra):
    row = {'id': 'L1', 'kind': 'session', 'pid': 4242, 'started': time.time()}
    row.update(extra)
    return row


def _fake_process(monkeypatch, alive_before):
    from claude_sessions import proc
    state = {'killed': [], 'dead': False}

    def pid_alive(pid):
        if state['dead']:
            return False
        return alive_before

    def kill_tree(popen):
        state['killed'].append(popen.pid)
        state['dead'] = True

    monkeypatch.setattr(proc, 'pid_alive', pid_alive)
    monkeypatch.setattr(proc, 'kill_tree', kill_tree)
    monkeypatch.setattr(proc, 'kill_pid_tree', lambda pid, ct: state['killed'].append(pid) or True)
    return state


def test_stop_refuses_an_unverifiable_pid_by_default(monkeypatch, tmp_path):
    from claude_sessions import loops
    state = _fake_process(monkeypatch, None)
    loops._save([_loop_row(create_time=7)], str(tmp_path))
    ok, _ = loops.stop('L1', str(tmp_path))
    assert ok is False and state['killed'] == []


def test_stop_anyway_kills_an_unverifiable_pid_only_when_asked(monkeypatch, tmp_path):
    from claude_sessions import loops
    state = _fake_process(monkeypatch, None)
    loops._save([_loop_row(create_time=7)], str(tmp_path))
    ok, _ = loops.stop('L1', str(tmp_path), anyway=True)
    assert ok is True and state['killed'] == [4242]


def test_a_row_without_create_time_and_unknown_pid_is_listed_as_running(monkeypatch, tmp_path):
    from claude_sessions import loops
    _fake_process(monkeypatch, None)
    loops._save([_loop_row()], str(tmp_path))
    (row,) = loops.listing(str(tmp_path), with_activity=False)
    assert row['running'] is True


def test_the_api_passes_the_stop_anyway_flag_through(monkeypatch):
    from claude_sessions import gui_api, loops
    seen = []
    monkeypatch.setattr(loops, 'stop', lambda lid, cfg, anyway=False: seen.append(anyway) or (True, 'ok'))
    gui_api.api_loop_stop({}, {'id': 'L1', 'anyway': True})
    assert seen == [True]


# ── Q-11 (a) a dangling e-stop sentinel is not "no sentinel"; re-arm refused ──

def _dangling_sentinel(monkeypatch, tmp_path):
    # a dangling link: the name exists (lexists) but its target does not, so open() raises
    # FileNotFoundError exactly as it does for an absent file
    from archeus.node import local
    sentinel = str(tmp_path / 'STOP')
    real_lexists = os.path.lexists
    monkeypatch.setattr(os.path, 'lexists', lambda p: p == sentinel or real_lexists(p))
    monkeypatch.setattr(local, 'stop_sentinel', lambda: sentinel)
    return local


def test_estop_token_is_not_empty_for_a_dangling_sentinel(monkeypatch, tmp_path):
    local = _dangling_sentinel(monkeypatch, tmp_path)
    assert local.LocalNode.estop_token() != ''


def test_rearm_is_refused_while_the_sentinel_is_dangling(monkeypatch, tmp_path):
    from archeus.api import routes
    local = _dangling_sentinel(monkeypatch, tmp_path)
    ran = []
    req = types.SimpleNamespace(body={}, run=lambda *a, **k: ran.append(a))
    with pytest.raises(routes.Refused) as err:
        routes.rearm(req)
    assert err.value.status == 409 and ran == []


# ── Q-16 broker drains a connection only after a served response ──

class _Conn:
    def getsockname(self):
        return ('127.0.0.1', 1)

    def getpeername(self):
        return ('127.0.0.1', 2)

    def makefile(self, *a, **k):
        return io.BytesIO(b'')

    def sendall(self, data):
        pass


def _listener(monkeypatch, order, serve):
    from archeus.node import broker_listener as BL
    monkeypatch.setattr(BL.wire, '_drain', lambda sock: order.append('drain'))
    monkeypatch.setattr(BL, '_close', lambda sock: order.append('close'))
    backend = types.SimpleNamespace(attest=lambda ctx: 'evidence', release=lambda ctx, ev: None)
    listener = BL._Listener(None, 0, backend, None, None)
    listener._transport = types.SimpleNamespace(broker=types.SimpleNamespace(
        serve=serve, _clock=lambda: 0.0))
    listener._admit = lambda ctx, evidence: ('principal', None)
    listener._still = lambda ctx, evidence: True
    return listener


def test_a_served_connection_is_drained_before_close(monkeypatch):
    order = []
    listener = _listener(monkeypatch, order, lambda *a, **k: order.append('served'))
    listener.handle(_Conn())
    assert order == ['served', 'drain', 'close']


def test_a_connection_whose_serve_fails_is_closed_without_drain(monkeypatch):
    order = []

    def serve(*a, **k):
        raise RuntimeError('client went away')

    listener = _listener(monkeypatch, order, serve)
    listener._refused = lambda why: order.append('refused')
    listener.handle(_Conn())
    assert order == ['refused', 'close']


# ── Q-17 origin_windows: no re-attest for a key with no stored first binding ──

def _ow_readers():
    clock = lambda: 1000.0
    return types.SimpleNamespace(
        reattest=True,
        attest_kwargs=lambda port: {'remote_port': port, 'clock': clock},
        recheck_kwargs=lambda: {'clock': clock})


def test_an_absent_key_generation_is_refused_and_not_re_attested(monkeypatch):
    from archeus.api import origin
    from archeus.node import attest as _attest, origin_windows as ow
    calls = []
    monkeypatch.setattr(_attest, 'attest_peer',
                        lambda **kw: calls.append(kw) or _attest.AttestResult(False, None, ()))
    monkeypatch.setattr(_attest, 'binding_valid',
                        lambda b, **kw: _attest.AttestResult(False, None, (_attest.EXPIRED,)))
    readers = _ow_readers()
    backend = ow.WindowsOriginBackend(readers=readers)
    binding = _attest.ProcessBinding(54321, 10, 5.0, 1000.0, False)
    ctx = origin.ConnectionContext(object(), ('127.0.0.1', 8731), ('127.0.0.1', 54321), 'g-absent')
    ev = types.SimpleNamespace(process_binding=binding)
    assert backend.valid(ctx, ev) is False
    assert calls == []
    assert 'g-absent' not in backend._rebound


def test_a_loser_of_a_concurrent_re_attest_waits_and_reads_the_winner(monkeypatch):
    from archeus.api import origin
    from archeus.node import attest as _attest, origin_windows as ow
    first = _attest.ProcessBinding(54321, 10, 5.0, 1000.0, False)
    bound = _attest.ProcessBinding(54321, 10, 5.0, 1000.0, False)
    entered, gate = threading.Event(), threading.Event()

    def attest_peer(**kw):
        entered.set()
        gate.wait(5)
        return _attest.AttestResult(True, bound, ())

    monkeypatch.setattr(_attest, 'attest_peer', attest_peer)
    monkeypatch.setattr(_attest, 'binding_valid',
                        lambda b, **kw: _attest.AttestResult(b is bound, None,
                                                             () if b is bound else (_attest.EXPIRED,)))
    readers = _ow_readers()
    backend = ow.WindowsOriginBackend(readers=readers)
    ctx = origin.ConnectionContext(object(), ('127.0.0.1', 8731), ('127.0.0.1', 54321), 'g-race')
    ev = types.SimpleNamespace(process_binding=first)
    backend._rebound['g-race'] = (first, first, None)
    out = {}
    winner = threading.Thread(target=lambda: out.setdefault('w', backend.valid(ctx, ev)))
    winner.start()
    assert entered.wait(5)
    loser = threading.Thread(target=lambda: out.setdefault('l', backend.valid(ctx, ev)))
    loser.start()
    time.sleep(0.2)
    gate.set()
    winner.join(5)
    loser.join(5)
    assert out == {'w': True, 'l': True}


# ── Q-18 / Q-19 pins: keep as built ──

def test_instant_upper_bound_is_the_windows_localtime_limit():
    from archeus.core.domain import instants
    assert instants.instant('3000-12-31T23:59:59.999999+00:00') is not None
    assert instants.instant('3001-01-01T00:00:00+00:00') is None


def test_read_json_raises_on_an_unreadable_file(tmp_path):
    from archeus.harnesses import base
    with pytest.raises(OSError):
        base.read_json(str(tmp_path))


# ── Q-20 a .archeus that is a link is refused, message says so ──

def test_a_link_archeus_is_refused_with_is_a_link(monkeypatch, tmp_path):
    from archeus.core.sessions import service
    real_islink = os.path.islink
    monkeypatch.setattr(os.path, 'islink',
                        lambda p: str(p).endswith('.archeus') or real_islink(p))
    with pytest.raises(ValueError) as err:
        service._deliver(str(tmp_path), str(tmp_path / 'x.json'), {})
    assert str(err.value).endswith('is a link')


# ── Q-21 the GUI launch leaves the perm/effort vocabulary to the harness builder ──

def test_gui_launch_does_not_refuse_a_perm_the_server_vocabulary_lacks(monkeypatch, tmp_path):
    from claude_sessions import gui, harnesses
    launched = []
    monkeypatch.setattr(harnesses, 'of', lambda cfgdir=None: {
        'perms': ['default'], 'efforts': [''], 'sandboxes': []})
    monkeypatch.setattr(gui, 'launch_session',
                        lambda *a, **k: launched.append(a) or (True, ''))
    gui._api_launch({}, {'path': str(tmp_path), 'enc': 'p', 'perm': 'bogus'})
    assert len(launched) == 1


# ── Q-22 an installed agent keeps the source file's mode ──

def test_an_installed_agent_copies_the_source_mode(monkeypatch, tmp_path):
    import shutil
    from claude_sessions import hooks as h, provision
    src = tmp_path / 'src' / 'reviewer.md'
    src.parent.mkdir()
    src.write_text('agent', encoding='utf-8')
    cfg = tmp_path / 'acct'
    cfg.mkdir()
    calls = []
    real = shutil.copymode
    monkeypatch.setattr(shutil, 'copymode', lambda s, d: calls.append(s) or real(s, d))
    monkeypatch.setattr(h, 'account_dirs', lambda: [('src', str(src.parent))])
    monkeypatch.setattr(provision, '_state', lambda n, dd: {
        'marketplaces': {}, 'hooks': {}, 'skills': {}, 'agents': {'reviewer.md': str(src)}})
    d = {'accounts': [{'name': 'acct', 'dir': str(cfg), 'have': {'claude_md': False},
                       'missing': {'agents': ['reviewer.md']}}], 'plugin_sources': {}}
    out = provision.apply(d, kinds=('agents',))
    assert [ok for _, _, _, ok in out] == [True]
    assert calls == [str(src)]


# ── Q-23 brand migration retry capped at 5 failed runs in 30 days ──

def _migration_store(monkeypatch, tmp_path):
    from claude_sessions import config as _c, migrate
    monkeypatch.setattr(_c, 'settings_file', str(tmp_path / 'archeus.json'))
    monkeypatch.setattr(migrate, '_old_config_dirs', lambda: [str(tmp_path)])
    monkeypatch.setattr(migrate, '_has_old_artifacts', lambda dirs: True)
    monkeypatch.setattr(migrate, '_encoded_folders', lambda cfgdir: ['enc'])
    monkeypatch.setattr(migrate.store, 'project_folder', lambda cfgdir, enc: 'folder')
    monkeypatch.setattr(migrate, '_migrate_project',
                        lambda base, moved, failed: failed.append((base, 'locked')))
    from claude_sessions import paths
    monkeypatch.setattr(paths, 'find_actual_path', lambda enc, folder=None: None)
    return migrate


def test_brand_migration_stops_retrying_after_five_failed_runs(monkeypatch, tmp_path):
    migrate = _migration_store(monkeypatch, tmp_path)
    for _ in range(5):
        assert migrate.pending() is True
        migrate.run()
    assert migrate.pending() is False


def test_old_failed_brand_migration_attempts_do_not_count(monkeypatch, tmp_path):
    migrate = _migration_store(monkeypatch, tmp_path)
    old = int(time.time()) - 31 * 86400
    (tmp_path / 'brand-migration-attempts.json').write_text(json.dumps([old] * 5), encoding='utf-8')
    assert migrate.pending() is True

