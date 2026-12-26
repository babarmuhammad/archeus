"""R52 probes for the harness slice: `archeus/harnesses/base.py` (broker launch and
eligibility, private profile resume, verifier and isolated environments, MCP config
sweep, stream rewrite and the seen-table bound), `archeus/harnesses/hook.py` (wait
bound, sequence numbers, request digest) and `archeus/harnesses/sources.py`, which
the existing per-branch suites already cover line by line, so it gets no probe here.
Synthetic values, tmp_path and monkeypatched environment only: no process, no network,
no Windows-only call.
"""

import os

import pytest

from archeus.core.domain import ids
from archeus.harnesses import base, hook
from archeus.infra.paths import MCP_CONFIG, run_dir

TOKEN = 'brk_' + 'B' * 43
WIDTH = 50


def _line(text):
    return text.encode('ascii').ljust(WIDTH - 1) + b'\n'


def _quiet_lines(count):
    return b''.join(_line('{"type":"progress","n":%03d}' % i) for i in range(count))


@pytest.fixture
def home(tmp_path, monkeypatch):
    run = tmp_path / 'archeus'
    run.mkdir()
    monkeypatch.setenv('ARCHEUS_HOME', str(run))
    monkeypatch.setattr(base, '_WINDOWS', False)
    monkeypatch.setenv('PATH', '')
    for k in ('TEMP', 'TMP'):
        monkeypatch.setenv(k, str(tmp_path / 'core-temp'))
    return tmp_path


def test_broker_eligibility_admits_only_api_key_and_provider_proxy_on_claude_code():
    assert base.broker_eligible('claude_code', 'api_key')
    assert base.broker_eligible('claude_code', 'provider_proxy')
    assert not base.broker_eligible('claude_code', 'subscription')
    assert not base.broker_eligible('claude_code', None)
    assert not base.broker_eligible('codex', 'api_key')
    assert not base.broker_eligible('no_such_harness', 'api_key')


def test_broker_launch_points_only_at_its_loopback_bridge_and_repr_hides_the_token():
    launch = base.BrokerLaunch(port=8765, token=TOKEN)
    assert launch.env() == {'ANTHROPIC_BASE_URL': 'http://127.0.0.1:8765',
                            'ANTHROPIC_AUTH_TOKEN': TOKEN,
                            'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1'}
    assert TOKEN not in repr(launch)


def test_a_resume_refuses_without_its_private_config_and_creates_nothing(home):
    paths = base.ExecPaths(ids.new_id('execution'))
    with pytest.raises(OSError, match='gone'):
        base._private_dirs(paths, 2)
    assert not os.path.exists(paths.config)
    assert not os.path.exists(paths.tmp)

    base._private_dirs(paths, 1)
    assert os.path.isdir(paths.config) and os.path.isdir(paths.tmp)
    base._private_dirs(paths, 2)


def test_a_verifier_with_no_staged_toolchain_refuses_before_building_anything(home):
    scratch = home / 'scratch'
    scratch.mkdir()
    with pytest.raises(ValueError, match='none was given'):
        base._verifier_env([], str(scratch))


def test_isolated_block_carries_the_broker_env_and_refuses_a_different_base_url(home):
    eid = ids.new_id('execution')
    spec = base.ExecutionSpec(execution_id=eid, prompt='go', workdir=str(home / 'work'),
                              broker=base.BrokerLaunch(port=9, token=TOKEN))
    env = base._isolated_env(spec, base.ExecPaths(eid))
    assert env['ANTHROPIC_BASE_URL'] == 'http://127.0.0.1:9'
    assert env['ANTHROPIC_AUTH_TOKEN'] == TOKEN

    same = dict(spec.__dict__, env={'ANTHROPIC_AUTH_TOKEN': TOKEN})
    assert base._isolated_env(base.ExecutionSpec(**same), base.ExecPaths(eid))[
        'ANTHROPIC_AUTH_TOKEN'] == TOKEN

    other = dict(spec.__dict__, env={'ANTHROPIC_BASE_URL': 'http://127.0.0.1:1'})
    with pytest.raises(ValueError, match='ANTHROPIC_BASE_URL'):
        base._isolated_env(base.ExecutionSpec(**other), base.ExecPaths(eid))


def test_the_boot_sweep_drops_mcp_configs_nobody_watches_and_skips_other_folders(home):
    watched, unwatched = ids.new_id('execution'), ids.new_id('execution')
    for eid in (watched, unwatched):
        p = base.ExecPaths(eid)
        os.makedirs(p.res, exist_ok=True)
        with open(p.mcp, 'w', encoding='utf-8') as f:
            f.write('{}')
    junk = os.path.join(run_dir(), 'exec', 'not-an-execution', 'res')
    os.makedirs(junk)
    junk_file = os.path.join(junk, MCP_CONFIG)
    with open(junk_file, 'w', encoding='utf-8') as f:
        f.write('{}')

    base.sweep_mcp_configs({watched})

    assert os.path.exists(base.ExecPaths(watched).mcp)
    assert not os.path.exists(base.ExecPaths(unwatched).mcp)
    assert os.path.exists(junk_file)


def test_a_missing_stream_answers_no_events_and_keeps_the_offset(home):
    assert base.read_stream(str(home / 'absent.jsonl'), 7) == ([], 7)


def test_the_stream_table_holds_at_most_256_streams_and_drops_the_oldest(home):
    base._SEEN.clear()
    paths = []
    for i in range(base._SEEN_MAX + 1):
        p = home / ('%03d.jsonl' % i)
        p.write_bytes(b'{"type":"x"}\n')
        paths.append(str(p))
    for p in paths:
        base.read_stream(p)
    assert len(base._SEEN) == base._SEEN_MAX
    assert paths[0] not in base._SEEN
    assert paths[-1] in base._SEEN


def test_a_rewritten_stream_is_folded_again_so_a_key_open_before_the_offset_stays_redacted(
        home):
    p = home / 'stream.jsonl'
    p.write_bytes(_quiet_lines(2))
    _, old_offset = base.read_stream(str(p), 0)
    p.write_bytes(_line('-----BEGIN OPENSSH PRIVATE KEY-----')
                  + _line('ordinary words inside the block')
                  + _line('more plain words here')
                  + _line('-----END OPENSSH PRIVATE KEY-----')
                  + _quiet_lines(2))

    tail, _ = base.read_stream(str(p), old_offset)
    full, _ = base.read_stream(str(p), 0)

    assert tail and tail == full[len(full) - len(tail):]
    assert not any('OPENSSH' in e.get('text', '') for e in tail)
    assert 'more plain words here' not in [e.get('text') for e in tail]


def test_the_hook_wait_is_read_exactly_and_bounded_to_its_ceiling():
    assert hook.wait_s('2.5') == 2.5
    assert hook.wait_s(' 7 ') == 7.0
    assert hook.wait_s('0') == 0.0
    assert hook.wait_s('1e400') == hook.MAX_WAIT_S
    assert hook.wait_s('inf') == hook.MAX_WAIT_S
    assert hook.wait_s('nan') == 60.0
    assert hook.wait_s('-1') == 60.0
    assert hook.wait_s('abc') == 60.0


def test_the_hook_sequence_skips_gaps_and_names_it_cannot_read_as_numbers(tmp_path):
    box = tmp_path / 'req'
    box.mkdir()
    for name in ('2.lock', '3.req.json', '².req.json', 'halted.json', '9.lock'):
        (box / name).write_text('x', encoding='utf-8')

    seq = hook._reserve(str(box), {'tool': 'Bash'})

    assert seq == 10
    assert (box / '10.req.json').read_text(encoding='utf-8').count('"seq": 10') == 1


def test_the_request_digest_ignores_key_order_and_changes_with_content():
    a = {'tool': 'Bash', 'input': {'x': 1, 'y': 2}, 'seq': 3}
    b = {'seq': 3, 'input': {'y': 2, 'x': 1}, 'tool': 'Bash'}
    assert hook.request_digest(a) == hook.request_digest(b)
    assert hook.request_digest(a) != hook.request_digest(dict(a, seq=4))
