"""R52 probes for archeus/core/sessions (the delivery copy path, the opening text, the
cwd containment boundary, the atomic delivery write) and archeus/node/broker.py
check_destination (which upstream addresses a grant may reach). Covered already by
test_gaps_core_sessions_service, test_gaps27_core_sessions_world_b, test_fix_sessions_
service, test_gaps22_sessions_service_a and the six broker files that name
check_destination. Fakes only: no network, no process, tmp_path for every file, and
resolution injected so no DNS lookup happens.
"""

import os
from types import SimpleNamespace

import pytest

from archeus.core.sessions import service
from archeus.node import broker


# ── sessions: the delivery copy and the working directory ───────────────────

def test_the_delivery_copy_lives_under_the_working_directorys_archeus_folder(tmp_path):
    path = service.delivery_path(str(tmp_path), 'ses_1')
    assert path == os.path.join(str(tmp_path), '.archeus', 'sessions', 'ses_1.md')


def test_the_opening_names_the_file_and_grants_nothing():
    text = service.opening('ses_1', '/w/.archeus/sessions/ses_1.md', 'the plan')
    assert '/w/.archeus/sessions/ses_1.md' in text and 'the plan' in text
    assert 'grants no permission' in text


def test_a_delivery_replaces_the_copy_and_leaves_no_temporary_file(tmp_path):
    path = str(tmp_path / 'sessions' / 'ses_1.md')
    service._deliver(path, b'first')
    service._deliver(path, b'second')
    with open(path, 'rb') as f:
        assert f.read() == b'second'
    assert sorted(os.listdir(os.path.dirname(path))) == ['ses_1.md']


class _Read:
    def __enter__(self):
        return object()

    def __exit__(self, *_):
        return False


def _service(monkeypatch, root_paths):
    svc = object.__new__(service.SessionService)
    project = SimpleNamespace(entity=SimpleNamespace(root_paths=list(root_paths)))
    svc.db = SimpleNamespace(read=lambda: _Read())
    monkeypatch.setattr(service.rows, 'get', lambda conn, cls, pid: project)
    return svc


def test_a_relative_or_missing_working_directory_is_refused(monkeypatch, tmp_path):
    svc = _service(monkeypatch, [])
    with pytest.raises(ValueError, match='not absolute'):
        svc._checked_cwd('relative/dir', None)
    with pytest.raises(ValueError, match='not a directory'):
        svc._checked_cwd(str(tmp_path / 'absent'), None)


def test_a_working_directory_inside_a_project_root_is_accepted(monkeypatch, tmp_path):
    root = tmp_path / 'app'
    (root / 'sub').mkdir(parents=True)
    svc = _service(monkeypatch, [str(root)])
    svc._checked_cwd(str(root / 'sub'), 'prj_1')


def test_a_sibling_that_only_shares_the_root_prefix_is_outside_the_project(monkeypatch,
                                                                         tmp_path):
    (tmp_path / 'app').mkdir()
    (tmp_path / 'app2').mkdir()
    svc = _service(monkeypatch, [str(tmp_path / 'app')])
    with pytest.raises(ValueError, match='outside the project'):
        svc._checked_cwd(str(tmp_path / 'app2'), 'prj_1')


# ── node/broker.py: which addresses an upstream may reach ───────────────────

def _resolving(*addrs):
    return lambda host, port: list(addrs)


def test_a_provider_proxy_is_an_exact_loopback_http_endpoint():
    got = broker.check_destination(broker.Upstream('http://127.0.0.1:8080', 'provider_proxy'))
    assert got == ['127.0.0.1']


@pytest.mark.parametrize('url', ['https://127.0.0.1:8080', 'http://example.invalid:8080',
                                 'http://127.0.0.1'])
def test_a_provider_proxy_that_is_not_loopback_http_with_a_port_is_refused(url):
    with pytest.raises(broker.Refused) as e:
        broker.check_destination(broker.Upstream(url, 'provider_proxy'))
    assert e.value.status == 403


@pytest.mark.parametrize('url', ['https://user:pw@api.example.invalid',
                                 'https://api.example.invalid/?q=1',
                                 'https://api.example.invalid/#frag'])
def test_an_upstream_with_credentials_a_query_or_a_fragment_is_not_a_plain_host(url):
    with pytest.raises(broker.Refused):
        broker.check_destination(broker.Upstream(url, 'https'), resolve=_resolving('8.8.8.8'))


def test_an_https_upstream_that_resolves_to_public_addresses_is_admitted_sorted_and_once():
    got = broker.check_destination(broker.Upstream('https://api.example.invalid', 'https'),
                                   resolve=_resolving('9.9.9.9', '8.8.8.8', '8.8.8.8'))
    assert got == ['8.8.8.8', '9.9.9.9']


def test_one_private_address_among_public_ones_refuses_the_whole_upstream():
    with pytest.raises(broker.Refused, match='non-public'):
        broker.check_destination(broker.Upstream('https://api.example.invalid', 'https'),
                                 resolve=_resolving('8.8.8.8', '10.0.0.5'))


@pytest.mark.parametrize('addr', ['::ffff:127.0.0.1', '::ffff:10.0.0.1', '127.0.0.1',
                                  '100.64.0.1', '0.0.0.0', '::1'])
def test_non_global_addresses_are_refused_including_mapped_ones(addr):
    with pytest.raises(broker.Refused):
        broker.check_destination(broker.Upstream('https://api.example.invalid', 'https'),
                                 resolve=_resolving(addr))


def test_an_upstream_that_does_not_resolve_is_a_502_and_not_retried():
    with pytest.raises(broker.Refused) as e:
        broker.check_destination(broker.Upstream('https://api.example.invalid', 'https'),
                                 resolve=lambda host, port: (_ for _ in ()).throw(OSError()))
    assert e.value.status == 502


@pytest.mark.xfail(strict=True, reason='archeus/node/broker.py:check_destination, lines 167-210 '
                   'admits 64:ff9b::7f00:1 (NAT64 for 127.0.0.1): it is is_global, and a local '
                   'NAT64 gateway would carry the connection to loopback; refusing it changes '
                   'what an upstream may reach, so it is an owner decision, not a guard')
def test_a_nat64_address_that_embeds_loopback_is_refused():
    with pytest.raises(broker.Refused):
        broker.check_destination(broker.Upstream('https://api.example.invalid', 'https'),
                                 resolve=_resolving('64:ff9b::7f00:1'))
