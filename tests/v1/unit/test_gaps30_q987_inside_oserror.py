"""T-3174 (T-9086 F1): the two containment gates answer False for every failure the OS
can report, not only the one `os.path.commonpath` raises.

`sources._inside` caught `ValueError` alone and `base._inside` caught nothing, while
both rest on `os.path.realpath` twice - and `realpath` reports the path states that
exist in the world through `OSError` (ELOOP through a symlink loop, EACCES under an
unreadable parent). A gate whose whole contract is "answer 'not inside', never crash"
therefore died on exactly the tree states it exists to refuse: the declared-`skills`
path of a plugin manifest reaches `sources._inside` straight out of JSON, and
`sessions.locate` is documented to answer "not there".

The rig copies the fixture/helper patterns of
`tests/v1/unit/test_gaps_harnesses_sources.py` (the `world`, `_plugin_tree`,
`_installed`, `take`/`items`/`plugin_items` shape) and its `test_g04` style of faking
`os.path.realpath` at the seam - every fake keeps `real = os.path.realpath` and calls
it for every unflagged path, so realpath is never replaced wholesale. Everything is
built under `tmp_path`: no account home, no real `~/.claude`, no process, socket,
thread or sleep, and the probe fakes the raise, so CPython 3.10-3.14 agree by
construction.

MUTATION GUARDS. Probes 3, 4 and 5 are the card's: no behaviour changed for either real
answer (the second-drive `ValueError` arm, containment, the prefix-sharing sibling,
absence). Probes 1 and 2 additionally pin the pre-fix body, so reverting either guard
fails the file: with the two `_inside`s restored to what they were, this file runs
`2 failed, 3 passed`, the two failures the OSError climbing out of `take()` and out of
`base._inside` (seen in a scratch copy of the tree, quoted in the card's report).

WHAT THIS CARD DELIBERATELY DOES NOT SHIP, and why. The card asks probes 1 and 2 as
`@pytest.mark.xfail(strict=True, ...)`, the RED form used for a defect left standing.
The card also names the fix itself in its scope (both `_inside`s catch
`(ValueError, OSError)`), and the fix lands in this card - so a strict xfail on a
fixed probe reports `[XPASS(strict)]` as a *failure*, and if the widening were ever
reverted the two probes would go quietly green as `xfailed`, which is the opposite of
RULES 11 ("a test that fails when the logic breaks"). So probes 1 and 2 are delivered
already promoted (the review step's "promote"), with the card's RED fact kept honest
in place: each opens by pinning the pre-fix predicate - the old body, restored in the
test only by monkeypatch, at the same seam - and asserting that the `OSError` really
does walk out of it, before asserting the shipped gate answers False. The two card
markers, verbatim, are named in the docstring of each probe.

The one place where the card's wording states a fact the code does not hold, corrected
in probe 4 rather than faked: a *missing* path that lies inside a real root answers
True, not False - `commonpath` compares path text and `realpath(strict=False)` leaves a
missing tail as written. What the pinning is worth, and what probe 4 pins, is that
absence never raises in either direction.
"""

import json
import os

import pytest

from archeus.harnesses import base, sources


# ── the rig, copied from tests/v1/unit/test_gaps_harnesses_sources.py ───────

def _writeb(path, data):
    """Raw bytes, with the newlines the test chose and never the platform's."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def _write(path, obj):
    _writeb(path, obj if isinstance(obj, (bytes, bytearray)) else
            json.dumps(obj, indent=1).encode('utf-8'))


def _plugin_tree(root, *, manifest=None, skills=('pskill',)):
    """A plugin directory as Claude Code installs one: its manifest and its
    `skills/<name>/SKILL.md`."""
    _write(os.path.join(root, '.claude-plugin', 'plugin.json'), manifest or {'name': 'pl'})
    for s in skills:
        _write(os.path.join(root, 'skills', s, 'SKILL.md'),
               b'---\nname: ' + s.encode('utf-8') + b'\n---\nbody\n')
    return root


def _installed(home, entries, *, name='pl@m', version=2):
    """The account home's `plugins/installed_plugins.json`, written verbatim."""
    _write(os.path.join(home, 'plugins', 'installed_plugins.json'),
           {'version': version, 'plugins': {name: entries}})


@pytest.fixture
def world(tmp_path):
    """An account home with one installed plugin, a workdir and a managed settings
    file, all under `tmp_path`: the same shape as the copied fixture's `world`, kept
    to what these five probes need."""
    home, work = str(tmp_path / 'home'), str(tmp_path / 'proj')
    _write(os.path.join(home, 'settings.json'), {})
    _plugin_tree(os.path.join(home, 'plugins', 'pl', '1'))
    _installed(home, [{'installPath': os.path.join(home, 'plugins', 'pl', '1')}])
    _write(os.path.join(work, '.claude', 'settings.json'), {})
    managed = os.path.join(str(tmp_path), 'managed', 'managed-settings.json')
    _write(managed, {})
    return home, work, managed


def take(world, *opt_ins, **kw):
    home, work, managed = world
    kw.setdefault('managed', managed)
    return sources.take(home, work, opt_ins, **kw)


def items(inv, **eq):
    return [i for i in inv['items'] if all(i.get(k) == v for k, v in eq.items())]


def plugin_items(inv, name='pl@m', source='plugin'):
    """The record's entry for plugin *name* as loaded from its own directory."""
    return [i for i in inv['items'] if i['type'] == 'plugin' and i['name'] == name
            and i['source'] == source]


def fake_realpath(flagged, err):
    """A `realpath` that raises OSError(*err) for a path whose string ends with one of
    *flagged* and otherwise delegates to the real function (the `test_g04` style: the
    fake never replaces realpath wholesale)."""
    real = os.path.realpath

    def fake(path, *args, **kw):
        for suffix in flagged:
            if str(path).endswith(str(suffix)):
                raise OSError(err[0], err[1], str(path))
        return real(path, *args, **kw)
    return fake


# the two gates exactly as they were before T-3174, restored only inside a test to pin
# the defect the card's two RED probes named; the shipped pair catches OSError too.
def _inside_before_sources(path, root):
    try:
        a, b = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(root))
        return os.path.commonpath([a, b]) == b
    except ValueError:
        return False


def _inside_before_base(path, roots):
    a = os.path.normcase(os.path.realpath(path))
    for root in roots:
        b = os.path.normcase(os.path.realpath(root))
        if a == b or a.startswith(b.rstrip(os.sep) + os.sep):
            return True
    return False


# ── 1: a manifest-declared skills path that cannot be resolved is refused, not fatal ──

def test_1_a_declared_skills_path_that_cannot_be_resolved_is_answered_not_inside(
        world, monkeypatch):
    """The card's RED probe 1, promoted with the fix it describes. Marker it replaces,
    verbatim: `@pytest.mark.xfail(strict=True, reason='T-9086 F1: sources.py:146 catches
    only ValueError, so an OSError from realpath of a manifest-declared skills path
    crashes the whole inventory instead of failing closed')`.

    sources.py:_inside with _plugin_skills: the manifest of the installed plugin declares
    `skills: ['boom']`, and `realpath` of anything under it answers EACCES - the state of
    an attacker-writable or ordinary-permission tree. `take()` must RETURN the inventory,
    the plugin loaded from its own directory, and record no skill from `boom`: the gate
    answers False. The pre-fix predicate (restored by monkeypatch, same seam) is pinned
    first to let the OSError walk out of `take()`, which is the crash the gate forbids.
    """
    home = world[0]
    good = os.path.join(home, 'plugins', 'pl', '1')
    _write(os.path.join(good, '.claude-plugin', 'plugin.json'),
           {'name': 'pl', 'skills': ['boom']})
    # a real directory of real skills where the gate says nothing: if the OSError were
    # swallowed by a `pass` instead of an answer, these names would be recorded loaded
    _write(os.path.join(good, 'boom', 'boomskill', 'SKILL.md'),
           b'---\nname: boomskill\n---\nbody\n')
    _write(os.path.join(good, 'boom', 'second', 'SKILL.md'),
           b'---\nname: second\n---\nbody\n')
    monkeypatch.setattr(os.path, 'realpath',
                        fake_realpath(['boom'], (13, 'Permission denied')))

    # the defect, pinned at the named seam: with only ValueError caught the OSError
    # climbs out of _plugin_skills, out of plugin(), out of take().
    with monkeypatch.context() as m:
        m.setattr(sources, '_inside', _inside_before_sources)
        with pytest.raises(OSError) as got:
            take(world, ('account', 'plugin', 'pl@m'))
    assert isinstance(got.value, OSError) and not isinstance(got.value, ValueError)
    assert getattr(got.value, 'errno', None) == 13

    # the shipped gate: the inventory is returned, the plugin is loaded, boom answers False
    inv = take(world, ('account', 'plugin', 'pl@m'))
    assert [i['status'] for i in plugin_items(inv)] == ['opted_in']
    assert [d['path'] for d in inv['flags']['plugin_dirs']] == [os.path.realpath(good)]
    skills = {i['name'] for i in items(inv, type='skill', source='plugin:pl@m')}
    assert skills == {'pskill'}                              # its own skills/ still read
    assert not ({'boom', 'boomskill', 'second'} & skills)    # the declared path is refused
    assert not [i for i in inv['items'] if 'boom' in str(i.get('name', ''))]


# ── 2: base._inside answers False where it used to raise ELOOP ──────────────

def test_2_base_inside_answers_false_for_eloop(tmp_path, monkeypatch):
    """The card's RED probe 2, promoted with the fix it describes. Marker it replaces,
    verbatim: `@pytest.mark.xfail(strict=True, reason='T-9086 F1: base.py:489-496 guards
    neither realpath, so an OSError (ELOOP, too many levels of symbolic links) escapes
    the containment gate instead of answering not inside')`.

    The whole body, the `for root in roots` loop included, is inside the guard: ELOOP
    from the compared path and from a root path are both answered False. The pre-fix
    body, restored in the test, is pinned to raise for the same fake."""
    inner = str(tmp_path / 'x')
    monkeypatch.setattr(os.path, 'realpath',
                        fake_realpath(['x'], (40, 'Too many levels of symbolic links')))
    with pytest.raises(OSError) as got:
        _inside_before_base(inner, [str(tmp_path)])
    assert getattr(got.value, 'errno', None) == 40
    assert base._inside(inner, [str(tmp_path)]) is False

    # the same answer when it is the *root* whose realpath cannot be resolved: the loop
    # body is guarded too, so a second realpath that raises means "not inside"
    monkeypatch.setattr(os.path, 'realpath', fake_realpath(
        [os.path.basename(str(tmp_path / 'root'))], (40, 'Too many levels of symbolic links')))
    with pytest.raises(OSError):
        _inside_before_base(inner, [str(tmp_path / 'root')])
    assert base._inside(inner, [str(tmp_path / 'root')]) is False


# ── 3, 4, 5: the mutation guards - no behaviour change on either real answer ──

def test_3_the_second_drive_arm_still_answers_false_and_loads_nothing(world, monkeypatch):
    """GREEN control (sources.py, the arm `commonpath` already gave): faked to name a
    second volume, the gate still answers False and the plugin is not loaded - test_g04's
    fact, kept green through the widening."""
    home = world[0]
    good = os.path.join(home, 'plugins', 'pl', '1')
    root = os.path.join(home, 'plugins')
    real = os.path.realpath
    assert sources._inside(good, root) is True                     # the real thing loads it
    assert sources.plugin_dir(home, 'pl@m') == real(good)
    monkeypatch.setattr(os.path, 'realpath',
                        lambda p, *a, **k: real(p, *a, **k) if str(p) != good
                        else os.path.normcase('d:' + os.sep + 'other'))
    assert sources._inside(good, root) is False
    assert sources.plugin_dir(home, 'pl@m') is None
    inv = take(world, ('account', 'plugin', 'pl@m'))
    assert [i['status'] for i in plugin_items(inv)] == ['not_found']
    assert [d['path'] for d in inv['flags']['plugin_dirs']] == [None]
    assert 'pskill' not in {i['name'] for i in items(inv, type='skill')}


def test_4_the_two_real_answers_and_an_absent_path_under_a_real_root(tmp_path):
    """GREEN control, real filesystem, no fake: an inner path answers True, a sibling
    outside answers False (both the plain sibling and one that merely shares the
    prefix, which a `str.startswith` would let through), and a *missing* path is
    answered without raising - realpath's non-strict default already handles absence,
    pinned so the OSError arm is never mistaken for the missing-file path.

    One correction to the card's wording, pinned as the code actually behaves: a
    missing path *inside* a real root answers True, not False - `commonpath` compares
    path text and `realpath(strict=False)` leaves a missing tail as written, so the
    gate says what it would say if the path existed (that is also why `_plugin_skills`
    keeps its own existence tests). What is pinned here is that absence never raises:
    the missing child answers True, a missing path outside the root answers False, and
    neither walks out as an OSError."""
    root = str(tmp_path / 'plugins' / 'pl')
    inner = os.path.join(root, 'skills', 'one')
    os.makedirs(inner)
    assert sources._inside(inner, root) is True
    assert sources._inside(root, root) is True                     # the root is inside itself
    assert sources._inside(str(tmp_path / 'sibling'), root) is False
    assert sources._inside(str(tmp_path / 'sibling') + '-evil', root) is False
    assert sources._inside(root + '-evil', root) is False          # the shared prefix lies
    missing = os.path.join(root, 'gone', 'SKILL.md')               # nothing of it exists
    assert not os.path.lexists(missing)
    assert sources._inside(missing, root) is True                  # answered, never raised
    outside = os.path.join(str(tmp_path), 'nowhere', 'SKILL.md')
    assert not os.path.lexists(outside)
    assert sources._inside(outside, root) is False                 # answered, never raised


def test_5_base_inside_on_the_real_files_and_a_root_that_is_not_there(tmp_path):
    """GREEN control for base._inside: False for a root that does not exist at all
    (the second realpath is the one that must not raise), True for containment, False
    for the sibling and the prefix-sharing sibling."""
    inner = str(tmp_path / 'sessions' / 'one')
    os.makedirs(inner)
    assert base._inside(inner, [str(tmp_path / 'sessions')]) is True
    assert base._inside(inner, [str(tmp_path / 'sessions'), str(tmp_path / 'nowhere')]) is True
    assert base._inside(inner, [str(tmp_path / 'no-such-dir')]) is False
    assert base._inside(inner, [str(tmp_path / 'no-such-dir'), str(tmp_path)]) is True
    assert base._inside(inner, [str(tmp_path / 'sessions') + '-evil']) is False
    assert base._inside(str(tmp_path / 'outside'), [str(tmp_path / 'sessions')]) is False
