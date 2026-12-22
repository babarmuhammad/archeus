"""fyq666 F5: limit_hook and status_hook use one absolute-path rule for the owner dir, red first."""

import os

import pytest

from claude_sessions import limit_hook


@pytest.mark.skipif(os.name != 'nt', reason='a rooted path with no drive')
@pytest.mark.xfail(strict=True, reason=(
    'OWNER Q-09: limit_hook._owner_config_dir uses os.path.isabs, so a drive-less rooted transcript on '
    'Windows names a config dir (status_hook refuses it). The limit pins in test_gaps27_cs_hook_stdin_a break when the owner rule changes. '
    'Recommendation: switch to archeus.infra.paths.is_absolute when those pins move to the owner rule.'))
def test_a_drive_less_transcript_names_no_owner_account():
    # on Windows ntpath.isabs accepts a rooted path with no drive; status_hook refuses it
    assert limit_hook._owner_config_dir('\\projects\\p\\s.jsonl') is None
