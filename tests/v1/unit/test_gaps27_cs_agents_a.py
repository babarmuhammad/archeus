"""T-1855 · Probe the untested branches of claude_sessions/agents.py.

Source lines (claude_sessions/agents.py, this worktree):
 1. :36-52   + :120-122  name and frontmatter edges: empty model line, tools as a
                         comma string, non-str values written by write_agent
 2. :120-122 + :266-296  hostile and dot-led names stay one file in the agents dir
 3. :120-122             Windows device names (CON, COM1, ...) as file stems
 4. :599-709 + :592-597  a manifest-named file that is a symlink: the copy writes
                         through the link (:699, :706)
 5. :599-675             removing a manifest-named symlink removes only the link
 6. :408-425             deleting a symlinked library entry removes the link only
 7. :475-486             a category directory symlinked out of the library is refused
 8. :599-675 + :803-817  removal and index writes are idempotent when repeated
 9. :39-41 + :72-84      an unreadable agent is listed by its stem, never raises
10. :865-879             apply_descriptions_dir rewrites an unreadable file body-less
11. :266-296             write_agent_raw replaces an existing user agent silently
12. :152-161 + :408-411  ESC/BEL/CSI from a hostile name or description reach menu labels
13. :382-388             view_agent_file is strict UTF-8 while parse_agent is tolerant

Everything lives under tmp_path through harness.Sandbox, which repoints the config
root, the user profile and the library. Symlinks and the unreadable-file refusal
are faked or skipped where the OS will not allow them. No process, no socket, no
real agent file.
"""

import builtins
import json
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))

from harness import Sandbox
from claude_sessions import agents

_REAL_OPEN = builtins.open
OSC = '\x1b]52;c;SGk=\x07'
AGENT_MD = '---\nname: reviewer\ndescription: Use when reviewing code.\ntools: Read, Grep\n---\n\nBody line.\n'
RESERVED = ({'con', 'prn', 'aux', 'nul'}
            | {f'com{i}' for i in range(1, 10)}
            | {f'lpt{i}' for i in range(1, 10)})


def _link(link, target, directory=False):
    try:
        os.symlink(str(target), str(link), target_is_directory=directory)
    except (OSError, NotImplementedError) as e:
        pytest.skip(f'symlinks unavailable here: {e}')


def _link_file(link, target):
    """A symlink, or a hard link where the OS refuses symlinks (Windows without the
    privilege). Both make open('w') land in the target and os.remove drop only the
    name, which is all these probes lean on."""
    try:
        os.symlink(str(target), str(link))
    except (OSError, NotImplementedError):
        try:
            os.link(str(target), str(link))
        except OSError as e:
            pytest.skip(f'links unavailable here: {e}')


def _refuse_reads(monkeypatch, target):
    target = os.path.abspath(str(target))

    def fake_open(file, mode='r', *a, **kw):
        if os.path.abspath(str(file)) == target and not any(c in mode for c in 'wxa+'):
            raise PermissionError(13, 'simulated read refusal', target)
        return _REAL_OPEN(file, mode, *a, **kw)

    monkeypatch.setattr(agents, 'open', fake_open, raising=False)


def _proj(tmp_path):
    p = tmp_path / 'proj'
    p.mkdir()
    return p


def _dest(proj):
    d = proj / '.claude' / 'agents'
    d.mkdir(parents=True, exist_ok=True)
    return d


def _library(sb, text=AGENT_MD, name='reviewer'):
    d = sb.agents_lib / 'cat'
    d.mkdir(parents=True, exist_ok=True)
    p = d / f'{name}.md'
    p.write_text(text, encoding='utf-8')
    return p


def test_an_empty_model_line_lists_without_a_model_and_is_not_granted(monkeypatch, tmp_path):
    """agents.py:36-52 — `model:` with no value parses to '' and build_agents_json
    (:548) must leave the model key out rather than send an empty model."""
    sb = Sandbox(monkeypatch, tmp_path)
    p = sb.agents_lib / 'cat' / 'empty-model.md'
    p.parent.mkdir(parents=True)
    p.write_text('---\nname: empty-model\ndescription: Use when z.\nmodel:\n---\n\nBody\n',
                 encoding='utf-8')
    listed = agents.list_agents(str(p.parent))
    assert [(n, m) for n, _d, m, _p in listed] == [('empty-model', '')], listed

    entry = json.loads(agents.build_agents_json(['cat/empty-model']))['empty-model']
    assert 'model' not in entry, entry


def test_a_comma_tools_string_becomes_clean_names_for_the_grant(monkeypatch, tmp_path):
    """agents.py:548-560 — tools is split on commas and stripped; stray commas and
    spaces must not produce empty or padded tool names in the --agents JSON."""
    sb = Sandbox(monkeypatch, tmp_path)
    _library(sb, '---\nname: reviewer\ndescription: Use when z.\ntools: Read,  Grep ,,\n'
                 '---\n\nBody\n')

    entry = json.loads(agents.build_agents_json(['cat/reviewer']))['reviewer']

    assert entry['tools'] == ['Read', 'Grep'], entry


def test_write_agent_drops_falsy_values_and_stringifies_the_rest(tmp_path):
    """agents.py:55-68 — `if meta.get(k)` drops None, '' and 0; any other value is
    str()-ed into the line. A list must not crash the writer."""
    p = tmp_path / 'out' / 'x.md'

    assert agents.write_agent(str(p), {'name': 'x', 'description': None,
                                       'tools': ['Read', 'Grep'], 'model': 0,
                                       'category': ''}, 'Body\n')

    text = p.read_text(encoding='utf-8')
    fm = text.split('\n---', 1)[0]
    assert 'name: x' in fm and 'tools: ' in fm, fm
    assert 'description' not in fm and 'model' not in fm and 'category' not in fm, fm


@pytest.mark.parametrize('hostile', ['.hidden', '..', '.', '\x00evil', 'a\\b', 'a/b',
                                     '  ', '~root', 'C:evil', '../../escape'])
def test_a_hostile_or_dot_led_name_writes_one_plain_file_in_the_agents_dir(
        monkeypatch, tmp_path, hostile):
    """agents.py:120-122 + :266-296 — _slug keeps only [a-z0-9-], so no name can start
    with a dot, carry a separator or a NUL, or write outside the agents dir."""
    sb = Sandbox(monkeypatch, tmp_path)
    agents_dir = str(sb.cfg / 'agents')

    r = agents.write_agent_raw(AGENT_MD, hostile, scope='user')

    assert r['ok'] is True, r
    base = os.path.basename(r['path'])
    assert os.path.dirname(os.path.abspath(r['path'])) == os.path.abspath(agents_dir)
    assert re.fullmatch(r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.md', base) or base == 'agent.md', base
    assert os.listdir(agents_dir) == [base]


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: agents.py:120-122 _slug returns a Windows reserved device '
                      'name as the stem, so write_agent_raw writes device CON/COM1/... '
                      '(not a file) on Windows')
@pytest.mark.parametrize('name', ['CON', 'prn', 'aux', 'NUL', 'Com1', 'lpt9'])
def test_a_windows_device_name_is_not_used_as_an_agent_file_stem(name):
    """agents.py:120-122 — pure string check, the same on every OS. A stem in
    RESERVED becomes `<stem>.md`, which Windows still resolves to the device."""
    stem = agents._slug(name)
    assert stem not in RESERVED, f'{name!r} slugs to reserved {stem!r}'


def test_an_unreadable_agent_is_listed_by_its_stem_and_never_raises(monkeypatch, tmp_path):
    """agents.py:39-41 + :72-84 — a file that cannot be read keeps its place in the
    listing under its file stem with no description; the menu must not raise."""
    sb = Sandbox(monkeypatch, tmp_path)
    p = _library(sb)
    _refuse_reads(monkeypatch, p)

    listed = agents.list_agents(str(p.parent))

    assert [(n, d, m) for n, d, m, _p in listed] == [('reviewer', '', '')], listed


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: agents.py:876-879 apply_descriptions_dir writes back an '
                      'agent parse_agent could not read (:41 returns ({}, "")), so the '
                      'name and body are lost')
def test_an_unreadable_agent_is_not_rewritten_by_a_description_pass(monkeypatch, tmp_path):
    """agents.py:865-879 — parse_agent returns ({}, '') for a file it cannot read
    (:41), then apply_descriptions_dir sets description and writes the file back
    with no name and no body. The rewrite must not run on a file it could not read."""
    sb = Sandbox(monkeypatch, tmp_path)
    p = _library(sb)
    _refuse_reads(monkeypatch, p)

    agents.apply_descriptions_dir(str(p.parent), {'reviewer': 'A new trigger description.'})

    text = _REAL_OPEN(p, encoding='utf-8').read()
    assert 'Body line.' in text, text


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: agents.py:296 write_agent_raw opens the target with "w" '
                      'with no existence check, so an existing user agent is replaced '
                      'silently (gui_api.py:1840-1848 does the same)')
def test_write_agent_raw_does_not_silently_replace_an_existing_user_agent(monkeypatch, tmp_path):
    """agents.py:266-296 — the manual path asks before it overwrites (agents.py:209-210,
    pinned by test_gaps3_claude_sessions_agents_a.py:202). The AI and GUI writers have
    no such guard, so a generated agent can replace a hand-written one."""
    sb = Sandbox(monkeypatch, tmp_path)
    target = sb.cfg / 'agents' / 'reviewer.md'
    target.parent.mkdir(parents=True)
    own = '---\nname: reviewer\n---\n\nMY OWN WORK\n'
    target.write_text(own, encoding='utf-8')

    r = agents.write_agent_raw(AGENT_MD, 'reviewer', scope='user')

    assert r['ok'] is False or target.read_text(encoding='utf-8') == own, r


@pytest.mark.parametrize('routed', [False, True])
@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: agents.py:699 and :706 write through a symlink that '
                      'sits at a manifest-named path, so the copy overwrites the link '
                      'target outside the project')
def test_a_managed_name_that_is_a_symlink_does_not_write_outside(monkeypatch, tmp_path, routed):
    """agents.py:599-709 — the manifest lists reviewer.md, so the name counts as
    archeus's own and the copy overwrites it (:699/:706 open or copyfile the path).
    open() and copyfile() follow symlinks, so a link named reviewer.md pointing at a
    file outside the project receives the copy. The manifest sits in the repository,
    so a cloned repo can plant both the link and the record."""
    sb = Sandbox(monkeypatch, tmp_path)
    _library(sb)
    proj = _proj(tmp_path)
    dest = _dest(proj)
    victim_dir = tmp_path / 'outside'
    victim_dir.mkdir()
    victim = victim_dir / 'victim.md'
    victim.write_text('VICTIM\n', encoding='utf-8')
    _link_file(dest / 'reviewer.md', victim)
    (dest / '.archeus-managed.json').write_text(json.dumps(['reviewer.md']), encoding='utf-8')

    agents.sync_project_agents(str(proj), ['cat/reviewer'], routed=routed)

    assert victim.read_text(encoding='utf-8') == 'VICTIM\n', 'the copy wrote through the link'


@pytest.mark.parametrize('routed', [False, True])
def test_deselecting_a_managed_symlink_removes_the_link_and_not_its_target(
        monkeypatch, tmp_path, routed):
    """agents.py:668-675 — the removal loop checks isfile (which follows the link) and
    then os.remove, which removes the link itself. The target must survive."""
    sb = Sandbox(monkeypatch, tmp_path)
    _library(sb)
    proj = _proj(tmp_path)
    dest = _dest(proj)
    victim = tmp_path / 'outside.md'
    victim.write_text('KEEP\n', encoding='utf-8')
    _link_file(dest / 'reviewer.md', victim)
    (dest / '.archeus-managed.json').write_text(json.dumps(['reviewer.md']), encoding='utf-8')

    n = agents.sync_project_agents(str(proj), [], routed=routed)

    assert n == 0
    assert not os.path.lexists(dest / 'reviewer.md')
    assert victim.read_text(encoding='utf-8') == 'KEEP\n'


def test_deleting_a_symlinked_library_entry_removes_the_link_only(monkeypatch, tmp_path):
    """agents.py:408-425 — the delete action calls os.remove on the listed path. For
    a symlink that removes the link; the file it points to must not be touched."""
    sb = Sandbox(monkeypatch, tmp_path)
    victim = tmp_path / 'outside.md'
    victim.write_text('KEEP\n', encoding='utf-8')
    d = sb.agents_lib / 'cat'
    d.mkdir(parents=True)
    link = d / 'reviewer.md'
    _link_file(link, victim)
    monkeypatch.setattr(agents, 'menu', lambda items, title, **kw: 'delete')
    monkeypatch.setattr(agents, 'confirm', lambda *a, **kw: True)
    monkeypatch.setattr(agents, 'flash', lambda *a, **kw: None)

    agents._agent_detail(str(link))

    assert not os.path.lexists(link)
    assert victim.read_text(encoding='utf-8') == 'KEEP\n'


def test_a_category_symlinked_out_of_the_library_is_refused(monkeypatch, tmp_path):
    """agents.py:475-486 — find_library_agent resolves the path and requires it to stay
    under the library. A category folder that is a link to elsewhere must resolve to
    nothing, and a sync asking for it copies nothing."""
    sb = Sandbox(monkeypatch, tmp_path)
    sb.agents_lib.mkdir(parents=True, exist_ok=True)
    outside = tmp_path / 'outside-dir'
    outside.mkdir()
    (outside / 'x.md').write_text(AGENT_MD, encoding='utf-8')
    _link(sb.agents_lib / 'cat', outside, directory=True)
    proj = _proj(tmp_path)

    assert agents.find_library_agent('cat/x') is None
    assert agents.sync_project_agents(str(proj), ['cat/x'], routed=False) == 0
    assert not (proj / '.claude' / 'agents' / 'x.md').exists()


def test_a_repeated_removal_is_a_no_op_and_clears_the_record(monkeypatch, tmp_path):
    """agents.py:599-675 — once a managed file is removed and the record is empty the
    manifest goes too; a second sync with nothing selected must return 0 and not raise."""
    sb = Sandbox(monkeypatch, tmp_path)
    _library(sb)
    proj = _proj(tmp_path)
    dest = _dest(proj)

    assert agents.sync_project_agents(str(proj), ['cat/reviewer'], routed=False) == 1
    assert agents.sync_project_agents(str(proj), [], routed=False) == 0
    assert agents.sync_project_agents(str(proj), [], routed=False) == 0

    assert not (dest / 'reviewer.md').exists()
    assert not (dest / '.archeus-managed.json').exists()


def test_deleting_the_same_agent_twice_reports_the_second_as_failed(monkeypatch, tmp_path):
    """agents.py:421-425 — the second delete hits FileNotFoundError at os.remove and
    must be reported with ok=False, not raised out of the menu."""
    sb = Sandbox(monkeypatch, tmp_path)
    p = _library(sb)
    flashes = []
    monkeypatch.setattr(agents, 'menu', lambda items, title, **kw: 'delete')
    monkeypatch.setattr(agents, 'confirm', lambda *a, **kw: True)
    monkeypatch.setattr(agents, 'flash', lambda msg, ok=True, **kw: flashes.append((msg, ok)))

    agents._agent_detail(str(p))
    agents._agent_detail(str(p))

    assert flashes[0] == ('Agent deleted', True), flashes
    assert flashes[1][1] is False and flashes[1][0].startswith('Delete failed'), flashes


def test_writing_the_index_with_no_agents_twice_removes_nothing_and_does_not_raise(
        monkeypatch, tmp_path):
    """agents.py:803-817 — with no rows the index file is removed, and a missing file
    (OSError) is swallowed, so a repeat is a clean 0."""
    Sandbox(monkeypatch, tmp_path)
    proj = _proj(tmp_path)

    assert agents.write_agent_index(str(proj)) == 0
    assert agents.write_agent_index(str(proj)) == 0
    assert not (proj / '.claude' / agents.AGENT_INDEX).exists()


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: agents.py:152-161 builds menu labels from the raw '
                      'description and name, so OSC/BEL/CSI bytes reach the terminal '
                      '(render.row keeps them on unselected rows)')
def test_a_hostile_description_does_not_put_control_bytes_in_a_menu_label(monkeypatch, tmp_path):
    """agents.py:152-161 — view_agent_file runs _inert on file text (:386), but the
    category list does not. An OSC 52 clipboard write in a description reaches the
    menu label. The SGR codes from _c.C_DIM are expected; OSC, BEL and 8-bit CSI are not."""
    sb = Sandbox(monkeypatch, tmp_path)
    d = sb.agents_lib / 'cat'
    d.mkdir(parents=True)
    agents.write_agent(str(d / 'hostile.md'),
                       {'name': 'hostile', 'description': 'Use when ' + OSC + 'x'}, 'Body\n')
    captured = []
    monkeypatch.setattr(agents, 'menu', lambda items, title, **kw: captured.append(items))

    agents._category_browse('cat', None)

    labels = [label for label, _v in captured[0]]
    assert not any(c in l for l in labels for c in ('\x1b]', '\x07', '\x9b')), labels


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: agents.py:411 puts the raw frontmatter name into the '
                      'detail menu label, so ESC sequences in it reach the terminal')
def test_a_hostile_name_does_not_put_control_bytes_in_the_detail_menu(monkeypatch, tmp_path):
    """agents.py:408-411 — the detail screen prints `Name :` from the file's own
    frontmatter with no inert step, unlike the pager at :386."""
    sb = Sandbox(monkeypatch, tmp_path)
    d = sb.agents_lib / 'cat'
    d.mkdir(parents=True)
    p = d / 'hostile.md'
    p.write_text('---\nname: evil' + OSC + '\ndescription: Use when x.\n---\n\nBody\n',
                 encoding='utf-8')
    captured = []
    monkeypatch.setattr(agents, 'menu', lambda items, title, **kw: captured.append(items) or None)

    agents._agent_detail(str(p))

    labels = [label for label, _v in captured[0]]
    assert not any(c in l for l in labels for c in ('\x1b]', '\x07', '\x9b')), labels


@pytest.mark.xfail(strict=True, raises=AssertionError,
               reason='defect: agents.py:388 opens the file as strict UTF-8, while the '
                      'listing that shows it (:39) ignores undecodable bytes, so a '
                      'listed agent cannot be viewed')
def test_a_listed_agent_with_a_non_utf8_byte_can_still_be_viewed(monkeypatch, tmp_path):
    """agents.py:382-388 vs :39 — parse_agent reads with errors='ignore' and lists the
    file; view_agent_file reads strictly and flashes 'Read failed' instead."""
    sb = Sandbox(monkeypatch, tmp_path)
    d = sb.agents_lib / 'cat'
    d.mkdir(parents=True)
    p = d / 'latin.md'
    p.write_bytes(b'---\nname: lat\ndescription: caf\xe9 ok\n---\nBody\n')
    shown = []
    monkeypatch.setattr(agents, 'pager', lambda crumbs, lines, **kw: shown.append(lines))
    monkeypatch.setattr(agents, 'flash', lambda *a, **kw: None)

    agents.view_agent_file(str(p))

    assert shown and any('Body' in ln for ln in shown[0]), shown
