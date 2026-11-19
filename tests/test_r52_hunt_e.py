"""Round-52 hunt E: strict probes for defects in memory, config, skills and gui settings.

Each probe states the correct behaviour. Under plain pytest the candidate defect
makes it xfail; under --runxfail it must fail for the reason named in its docstring.
Everything lives in tmp_path; no account home, settings file or network is touched.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from claude_sessions import config, gui, memory, skills
from claude_sessions.gui_api import BadRequest


@pytest.mark.xfail(strict=True, reason="a non-dict entity from the unvalidated fallback parse passes through _extract")
def test_extract_drops_non_dict_entities_from_fallback_parse(monkeypatch):
    # Fails because _extract returns the bare string 'bare' in entities, and
    # _refresh_locked then calls e.get('name') on it, which raises AttributeError
    # and aborts the whole refresh.
    monkeypatch.setattr(memory, '_claude_json', lambda *a, **k: {
        'summary': 's',
        'entities': ['bare', {'name': 'Real', 'type': 'module', 'summary': 'x'}],
        'relations': ['junk'],
    })
    ex = memory._extract('corpus', '.', unit='r/m')
    assert all(isinstance(e, dict) for e in ex['entities'])
    assert all(isinstance(r, dict) for r in ex['relations'])
    assert [e['name'] for e in ex['entities']] == ['Real']


@pytest.mark.xfail(strict=True, reason="_migrate keeps a non-dict provenance, so later .get() on it raises")
def test_migrate_replaces_non_dict_provenance(tmp_path):
    # Fails because _migrate only checks entities and session_counter; a list in
    # 'provenance' survives and _changed_units calls prov.get(rel), raising.
    m = memory._migrate({'schema_version': memory.SCHEMA_VERSION, 'provenance': []})
    assert isinstance(m['provenance'], dict)


@pytest.mark.xfail(strict=True, reason="write_skill_raw overwrites an existing SKILL.md without asking")
def test_write_skill_raw_does_not_replace_existing_skill(tmp_path):
    # Fails because write_skill_raw calls write_atomic on the existing SKILL.md
    # and returns the dir; the user's earlier skill text is replaced silently.
    root = tmp_path / 'skills'
    first = skills.write_skill_raw(str(root), 'changelog', 'user-written body\n')
    assert first
    got = skills.write_skill_raw(str(root), 'changelog', 'generated body\n')
    text = (root / 'changelog' / 'SKILL.md').read_text(encoding='utf-8')
    assert got == '' and text == 'user-written body\n'


@pytest.mark.xfail(strict=True, reason="a negative headless budget is clamped to 0, which disables the spend cap")
def test_negative_headless_budget_is_refused_not_stored_as_no_cap(monkeypatch):
    # Fails because _api_settings clamps with max(0.0, ...) and stores 0.0;
    # budget_args() then returns no --max-budget-usd, so the cap is silently off.
    saved = []
    monkeypatch.setattr(gui, 'load_settings', lambda: dict(config._DEFAULT_SETTINGS))
    monkeypatch.setattr(gui, 'save_settings', lambda s: saved.append(dict(s)) or True)
    with pytest.raises(BadRequest):
        gui._api_settings({}, {'headless_budget_usd': -5})
    assert not saved or saved[-1].get('headless_budget_usd') != 0.0


@pytest.mark.xfail(strict=True, reason="migration crashes on a non-string provider_base_url")
def test_profile_name_tolerates_non_string_base_url():
    # Fails because _profile_name_for calls .strip() on a non-str base_url and
    # raises AttributeError, which aborts migrate_settings for that file.
    assert config._profile_name_for({'kind': 'anthropic', 'base_url': 5}) == 'Provider'
