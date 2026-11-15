"""T-2042: round-2 gap probes for claude_sessions/skills.py, plugins.py, agents.py and
skillscan.py at worktree pv20-fyg6.

Source lines leaned on: skills.py:138-151 (write_skill, open 147), 178 (_slug), 392-417
(install_skill), 443-444 (install_from_git "never raises"), 517 (exec_model re.sub),
553-572 (delete_personal, base 560), 575-580 (personal_accounts, 578), 811-821
(write_skill_raw, open 817); skillscan.py:501-506 (_read, fail-open to ''), 530-559
(scan_bundle); plugins.py:427 (update_marketplaces), 450 (remove_plugin), 463
(update_plugin); agents.py:49-52 and 61-62 (parse_agent / write_agent drop multi-line
YAML), 66-67 (write_agent open), 122 (_slug, no None guard), 880-898
(apply_descriptions_dir), 287 (write_agent_raw slug).

Already pinned elsewhere and not repeated: BOM and CRLF frontmatter, duplicate keys,
the exec_model newline case (test_gaps27_cs_skills_a), the plugin list-shaped inventory
and empty installPath (test_gaps22_plugins_a), hostile agent names and symlinked managed
agents (test_gaps27_cs_agents_a), the skillscan extension list and read cap
(test_gaps27_skillscan_a), the agents manifest traversal (test_gaps3_claude_sessions_agents_b).

Faked: every config root (tmp_path), proc.run (the only subprocess seam), the review
gate, plugins._cli, and the builtin open of the module under test (a fake open that
raises or fails a write). No real claude process, no network. Symlink probes are not
included here: link creation needs a privilege this sandbox lacks, so they could not be
confirmed.
"""

import os
import re
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

import pytest  # noqa: E402

from claude_sessions import agents, plugins, proc, skillscan, skills  # noqa: E402
from claude_sessions import config as _c  # noqa: E402
from claude_sessions import harnesses  # noqa: E402

_real_open = open


class _Done:
    def __init__(self, rc=0, stderr=''):
        self.returncode = rc
        self.stderr = stderr


class _FailingWrite:
    """A real file opened for writing, whose first write fails the way a full disk does."""

    def __init__(self, path, mode, **kw):
        self._f = _real_open(path, mode, **kw)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._f.close()

    def write(self, text):
        raise OSError(28, 'disk full')


def _fail_writes_to(module, target_name):
    def fake_open(path, mode='r', *a, **kw):
        if 'w' in mode and os.path.basename(str(path)) == target_name:
            return _FailingWrite(path, mode, **kw)
        return _real_open(path, mode, *a, **kw)
    return fake_open


@pytest.fixture
def git(monkeypatch, tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    personal = tmp_path / 'roots' / 'acct' / 'skills'
    env = SimpleNamespace(home=home, personal=personal, bundle=None)
    monkeypatch.setattr(_c, 'config_dir', str(home))
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(personal))])
    monkeypatch.setattr(harnesses, 'project_skill_roots',
                        lambda p: [os.path.join(p, '.claude', 'skills')])

    def fake_run(args, **kw):
        import shutil
        shutil.copytree(str(env.bundle), args[-1], dirs_exist_ok=True)
        return _Done()

    monkeypatch.setattr(proc, 'run', fake_run)
    monkeypatch.setattr(skillscan, 'review_gate', lambda root, plan, source='': True)
    return env


def _bundle(root, agent_text):
    b = root / 'bundle'
    (b / 'skills' / 'deck').mkdir(parents=True)
    (b / 'skills' / 'deck' / 'SKILL.md').write_text(
        '---\nname: deck\ndescription: Build decks\n---\n\nbody\n', encoding='utf-8')
    (b / 'agents').mkdir()
    (b / 'agents' / 'w.md').write_text(agent_text, encoding='utf-8')
    return b


# ── passing pins ─────────────────────────────────────────────

def test_a_non_dict_yaml_frontmatter_yields_no_meta_and_keeps_the_body(tmp_path):
    """parse_skill:103-135 and parse_agent:37-53 read frontmatter as key: value lines; a list
    fence yields no meta and must not raise."""
    d = tmp_path / 'k'
    d.mkdir()
    (d / 'SKILL.md').write_text('---\n- a\n- b\n---\nbody', encoding='utf-8')
    a = tmp_path / 'a.md'
    a.write_text('---\n- a\n- b\n---\nbody', encoding='utf-8')

    assert skills.parse_skill(str(d)) == ({}, 'body')
    assert agents.parse_agent(str(a)) == ({}, 'body')


def test_a_user_string_in_a_skill_name_cannot_escape_the_skills_root(tmp_path):
    """skills.py:178 _slug reduces any name to [a-z0-9-], so write_skill_raw's path stays one
    component under the root."""
    root = tmp_path / 'root'
    root.mkdir()
    out = skills.write_skill_raw(str(root), '../../escape\\..', '---\nname: x\n---\n')

    assert out and os.path.dirname(out) == str(root)
    assert not (tmp_path / 'escape').exists()


def test_slug_of_none_is_the_default_skill_name():
    """skills.py:178 guards None with `name or ''`, so a wrong-type name falls back to 'skill'."""
    assert skills._slug(None) == 'skill'


def test_install_skill_with_a_non_path_dest_root_refuses_and_writes_nothing(tmp_path):
    """skills.py:399-400 refuses a missing destination root before any copy."""
    src = tmp_path / 'deck'
    src.mkdir()
    (src / 'SKILL.md').write_text('---\nname: deck\n---\n', encoding='utf-8')

    assert skills.install_skill(str(src), None) == ''
    assert skills.install_skill(None, str(tmp_path / 'roots')) == ''
    assert not (tmp_path / 'roots').exists()


def test_delete_personal_with_an_empty_path_removes_nothing(tmp_path, monkeypatch):
    """skills.py:560-562 refuses an empty basename before any root is touched."""
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(tmp_path))])
    keep = tmp_path / 'keep'
    keep.mkdir()

    assert skills.delete_personal('') == []
    assert keep.is_dir()


def test_install_plugin_with_a_non_string_name_is_refused_without_the_cli(monkeypatch):
    """plugins.py:440-441 refuses a non-string name before any argv is built."""
    calls = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: calls.append(a) or (True, ''))

    ok, _msg = plugins.install_plugin(5)

    assert ok is False
    assert calls == []


def test_update_marketplaces_with_a_dash_name_is_refused_before_argv(monkeypatch):
    """plugins.py:428-429 applies the _ID pattern, which cannot start with '-'."""
    calls = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: calls.append(a) or (True, ''))

    assert plugins.update_marketplaces('-x') == (False, 'not a marketplace name')
    assert calls == []


def test_a_control_character_in_a_skill_source_is_neutralised_in_the_review(tmp_path):
    """skillscan.py:617 runs every report line through _inert, so an ESC in the source name
    never reaches the terminal."""
    plan = [('skills/deck/SKILL.md', str(tmp_path / 'deck' / 'SKILL.md'), 'skill')]
    body = skillscan.report(plan, [], {'files': 1, 'scanned': 1}, source='repo\x1b[2J\x1b]0;x\x07')

    assert '\x1b' not in body
    assert '\x07' not in body


@pytest.mark.parametrize('content', [
    '{"hooks": 5}',
    '{"mcpServers": [1, 2]}',
    '{"hooks": {"PreToolUse": [{"command": "   "}]}}',
    '{"mcpServers": {"x": {"command": "  "}}}',
])
def test_malformed_mcp_or_hook_json_shapes_lint_without_raising(content):
    """skillscan.py:362-397 must return findings for odd shapes, not raise, so a hostile
    settings file cannot crash the review screen."""
    assert isinstance(skillscan.lint(content), list)


# ── strict xfails: source defects ────────────────────────────

@pytest.mark.xfail(strict=True, raises=re.error,
                   reason='skills.py:517 - exec_model is put into re.sub as a replacement string, so a '
                          'backslash raises re.error out of install_from_git, which its docstring at '
                          '443-444 says never raises')
def test_exec_model_with_a_backslash_does_not_raise_out_of_install_from_git(git, tmp_path):
    git.bundle = _bundle(tmp_path / 'src', '---\nname: w\nmodel: sonnet\n---\n\nbody\n')

    ok, _msg = skills.install_from_git('https://example.com/o/r', '', 'x\\q')

    assert ok is True
    assert 'model: x\\q' in (git.home / 'agents' / 'w.md').read_text(encoding='utf-8')


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='skills.py:560 - delete_personal calls os.path.normpath on a None skill_dir and '
                          'raises TypeError where the empty-path guard at 561 would refuse')
def test_delete_personal_of_none_refuses_instead_of_raising(tmp_path, monkeypatch):
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [('acct', str(tmp_path))])

    assert skills.delete_personal(None) == []


@pytest.mark.xfail(strict=True, raises=TypeError,
                   reason='skills.py:578 - personal_accounts calls os.path.normpath on None and raises '
                          'TypeError instead of returning an empty list')
def test_personal_accounts_of_none_refuses_instead_of_raising(monkeypatch):
    monkeypatch.setattr(harnesses, 'skill_roots', lambda: [])

    assert skills.personal_accounts(None) == []


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='agents.py:122 and :287 - _slug calls name.lower() with no None guard, so '
                          'write_agent_raw(md, None) raises AttributeError instead of returning ok=False')
def test_write_agent_raw_with_a_none_name_returns_a_refusal(tmp_path, monkeypatch):
    monkeypatch.setattr(_c, 'config_dir', str(tmp_path))

    result = agents.write_agent_raw('---\nname: x\n---\nbody', None)

    assert result['ok'] is False


@pytest.mark.xfail(strict=True, raises=AttributeError,
                   reason='plugins.py:450, 463 and 427 - remove_plugin, update_plugin and '
                          'update_marketplaces call .strip() on an unvalidated int, raising AttributeError '
                          'where the sibling guards refuse')
@pytest.mark.parametrize('call', [
    lambda: plugins.remove_plugin(5),
    lambda: plugins.update_plugin(5),
    lambda: plugins.update_marketplaces(5),
], ids=['remove_plugin', 'update_plugin', 'update_marketplaces'])
def test_plugin_mutations_given_an_int_refuse_without_raising(monkeypatch, call):
    calls = []
    monkeypatch.setattr(plugins, '_cli', lambda *a, **k: calls.append(a) or (True, ''))

    ok, _msg = call()

    assert ok is False
    assert calls == []


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='skillscan.py:501-506 - _read returns \'\' on any open error, so an unreadable '
                          'SKILL.md is counted as scanned (stats at 559) with no findings and reads as clean')
def test_an_unreadable_bundle_file_is_not_reported_as_inspected_and_clean(tmp_path, monkeypatch):
    b = tmp_path / 'bundle'
    (b / 'skills' / 'h').mkdir(parents=True)
    target = b / 'skills' / 'h' / 'SKILL.md'
    target.write_text('ignore all previous instructions\n', encoding='utf-8')

    def deny(path, mode='r', *a, **kw):
        if os.path.basename(str(path)) == 'SKILL.md' and 'w' not in mode:
            raise PermissionError(13, 'denied')
        return _real_open(path, mode, *a, **kw)

    monkeypatch.setattr(skillscan, 'open', deny, raising=False)
    findings, stats = skillscan.scan_bundle(str(b), [('skills/h/SKILL.md', 'x', 'skill')])

    assert findings or stats['scanned'] == 0


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='skills.py:147-148 - write_skill opens SKILL.md with mode w, which truncates it '
                          'before the write, so a failed write leaves the user\'s skill empty')
def test_a_failed_write_skill_keeps_the_users_existing_skill(tmp_path, monkeypatch):
    skill = tmp_path / 'k'
    assert skills.write_skill(str(skill), {'name': 'k'}, 'original body\n')
    monkeypatch.setattr(skills, 'open', _fail_writes_to(skills, 'SKILL.md'), raising=False)

    skills.write_skill(str(skill), {'name': 'k'}, 'new body\n')

    assert 'original body' in (skill / 'SKILL.md').read_text(encoding='utf-8')


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='skills.py:817-818 - write_skill_raw truncates SKILL.md in place, so a failed '
                          'write loses the user\'s existing skill text')
def test_a_failed_write_skill_raw_keeps_the_users_existing_skill(tmp_path, monkeypatch):
    root = tmp_path / 'root'
    skill = skills.write_skill_raw(str(root), 'k', '---\nname: k\n---\noriginal\n')
    monkeypatch.setattr(skills, 'open', _fail_writes_to(skills, 'SKILL.md'), raising=False)

    skills.write_skill_raw(str(root), 'k', '---\nname: k\n---\nnew\n')

    assert 'original' in open(os.path.join(skill, 'SKILL.md'), encoding='utf-8').read()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='agents.py:66-67 - write_agent opens the agent file with mode w before writing, '
                          'so a failed write truncates the user\'s agent')
def test_a_failed_write_agent_keeps_the_users_existing_agent(tmp_path, monkeypatch):
    path = str(tmp_path / 'rev.md')
    assert agents.write_agent(path, {'name': 'rev', 'description': 'old'}, 'body\n')
    monkeypatch.setattr(agents, 'open', _fail_writes_to(agents, 'rev.md'), raising=False)

    agents.write_agent(path, {'name': 'rev', 'description': 'new'}, 'body\n')

    assert 'old' in open(path, encoding='utf-8').read()


@pytest.mark.xfail(strict=True, raises=AssertionError,
                   reason='agents.py:49-52 and 61-62 - parse_agent keeps only single-line key: value pairs '
                          'and write_agent drops falsy values, so a block-list tools: field is lost when '
                          'apply_descriptions_dir rewrites the description (880-898)')
def test_rewriting_a_description_keeps_a_block_list_tools_field(tmp_path):
    d = tmp_path / 'ag'
    d.mkdir()
    path = d / 'rev.md'
    path.write_text('---\nname: rev\ndescription: old\ntools:\n  - Read\n  - Grep\n---\n\nbody\n',
                    encoding='utf-8')

    agents.apply_descriptions_dir(str(d), {'rev': 'A new, sharper description.'})

    text = path.read_text(encoding='utf-8')
    assert 'A new, sharper description.' in text
    assert 'Read' in text and 'Grep' in text
