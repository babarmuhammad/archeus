"""Codex design review of the r53 spawn/inspection/hook cards: the mailbox listing and the
manifest read are bounded while they happen, not only checked before."""

import pytest

from archeus.core.world import inspection
from archeus.harnesses import hook


def test_a_mailbox_with_too_many_entries_is_not_listed_whole(tmp_path, monkeypatch):
    monkeypatch.setattr(hook, 'RESERVE_MAX_ENTRIES', 5)
    for i in range(20):
        (tmp_path / ('%d.lock' % (i + 1))).write_text('')
    with pytest.raises(OSError, match='too large'):
        hook._reserve(str(tmp_path), {'x': 1})


def test_a_manifest_that_grew_after_the_size_check_is_not_read_whole(tmp_path, monkeypatch):
    path = tmp_path / 'package.json'
    path.write_text('{"a": "' + 'x' * 400 + '"}')
    monkeypatch.setattr(inspection.os.path, 'getsize', lambda p: 10)
    with pytest.raises(OSError, match='larger than'):
        inspection._read(str(path), limit=100)


def test_a_folded_glob_is_enumerated_from_the_original_base_and_pattern(tmp_path, monkeypatch):
    """`src/*/../*/secret` is classified on its folded base, but the outside-link scan must
    start from the base the caller gave, not the folded one (Codex design-r53-sessions #2)."""
    import os

    from archeus.core.execution import canonical
    seen = []
    monkeypatch.setattr(canonical.os, 'walk', lambda top, **kw: seen.append(top) or iter(()))
    canonical.canonicalise('Glob', {'path': '.', 'pattern': 'src/*/../*/secret'},
                           {'workdir': str(tmp_path)})
    assert seen == [os.path.join(str(tmp_path), '.')]


@pytest.mark.parametrize('path', ['./.git/config', 'a/../.git/config', '.git//config',
                                  '.github/workflows/ci.yml', 'sub/.github/workflows/ci.yml'])
def test_an_automation_path_is_judged_after_it_is_normalised(path):
    from archeus.core.execution import origin
    assert origin.automation(path)


@pytest.mark.parametrize('op', ['glob', 'not_glob'])
def test_an_event_value_over_the_cap_passes_no_glob_test(op):
    # owner Q347: never judged on a cut value either, so `not_glob` cannot pass on one
    from archeus.core.automation import matcher
    value = 'x' * 300 + 'failed'
    fired, _ = matcher.matches({'kind': 'event', 'type': 'e', 'where': {'k': {op: '*failed'}}},
                               'e', {'k': value})
    assert fired is False
