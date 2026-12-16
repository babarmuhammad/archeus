"""fyq1653: four Codex findings (delta62, designr103).

1. canonical `_work_tree_escapes`: a joined `--work-tree=<dir>` must advance one token, not two,
   so a second `--work-tree` after it is still judged.
2. claude_md `_sidecar_baks`: a sidecar whose `baks` is not a list is ignored with a warning,
   not a TypeError out of upsert_block.
3. server `translate`: the secret redaction covers every string of the error body (nested dicts,
   GuardFailed reasons), before home scrubbing.
4. gateway `_OPENER`: no system or environment proxy is used (ProxyHandler({}), owner Q-05).
"""
import importlib
import json
import logging
import urllib.request
from types import SimpleNamespace

from archeus.api import routes, server
from archeus.core.application import errors
from archeus.core.execution import canonical as C
from claude_sessions import claude_md as cm
from claude_sessions import gateway

SECRET = 'sk-' + 'ant-' + 'probe' + 'x' * 20


def _rig(tmp_path):
    # forward slashes: a backslash path in a command string reaches the rule as `C:x` and is refused
    inside = str(tmp_path / 'ws').replace('\\', '/')
    outside = str(tmp_path / 'outside').replace('\\', '/')
    ctx = {'workdir': inside, 'branch': 'archeus/m/t', 'remotes': {'origin': 'github.com'}}
    return ctx, inside, outside


def _unclassified(cmd, ctx):
    actions, unclassified = C.command(cmd, dict(ctx))
    return unclassified, [a.target for a in actions]


# ── 1. joined --work-tree= advances one token ──

def test_a_joined_work_tree_does_not_hide_the_next_outside_work_tree(tmp_path):
    ctx, inside, outside = _rig(tmp_path)
    unclassified, targets = _unclassified(
        'git --work-tree=%s --work-tree=%s checkout -f HEAD' % (inside, outside), ctx)
    assert unclassified is True, targets


def test_a_separate_work_tree_still_skips_its_value_only(tmp_path):
    ctx, inside, outside = _rig(tmp_path)
    unclassified, targets = _unclassified(
        'git --work-tree %s --work-tree %s checkout -f HEAD' % (inside, outside), ctx)
    assert unclassified is True, targets


def test_an_in_workspace_joined_work_tree_is_still_not_refused(tmp_path):
    ctx, inside, _outside = _rig(tmp_path)
    unclassified, _targets = _unclassified(
        'git --work-tree=%s --work-tree=%s status' % (inside, inside), ctx)
    assert unclassified is False


# ── 2. a malformed `baks` in the sidecar ──

def _sidecar(proj, text):
    path = proj / cm.BAK_SIDECAR
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def test_a_null_baks_sidecar_is_ignored_with_a_warning(tmp_path, caplog):
    _sidecar(tmp_path, json.dumps({'baks': None}))
    with caplog.at_level(logging.WARNING):
        assert cm._sidecar_baks(str(tmp_path)) == []
    assert any('baks' in r.getMessage() for r in caplog.records)


def test_a_string_baks_sidecar_is_ignored(tmp_path):
    _sidecar(tmp_path, json.dumps({'baks': 'CLAUDE.md.bak'}))
    assert cm._sidecar_baks(str(tmp_path)) == []


def test_a_list_baks_sidecar_keeps_its_string_entries(tmp_path):
    _sidecar(tmp_path, json.dumps({'baks': ['CLAUDE.md.bak', 7]}))
    assert cm._sidecar_baks(str(tmp_path)) == ['CLAUDE.md.bak']


# ── 3. error body: secrets redacted in every string, not only why/id ──

def test_a_secret_in_a_guard_reason_is_not_echoed():
    result = SimpleNamespace(guard='label_ok', reason='task label ' + SECRET + ' is not allowed')
    e = errors.GuardFailed('plan', 'draft', 'open', 'submit', result)
    status, _code, detail, _headers = server.translate(e)
    assert status == 422
    assert SECRET not in json.dumps(detail)


def test_a_secret_in_a_nested_refusal_detail_is_not_echoed():
    e = routes.Refused(400, 'invalid_request', {'items': [{'note': SECRET}]})
    _status, _code, detail, _headers = server.translate(e)
    assert SECRET not in json.dumps(detail)


# ── 4. the upstream opener ignores system and environment proxies ──

def test_the_gateway_opener_has_no_system_proxy(monkeypatch):
    proxied = {'http': 'http://127.0.0.1:9', 'https': 'http://127.0.0.1:9'}
    monkeypatch.setattr(urllib.request, 'getproxies', lambda: proxied)
    try:
        importlib.reload(gateway)
        assert not any(isinstance(h, urllib.request.ProxyHandler)
                       for h in gateway._OPENER.handlers), gateway._OPENER.handlers
    finally:
        monkeypatch.undo()
        importlib.reload(gateway)
