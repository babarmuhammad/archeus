"""Qwen claims T-3241 / T-3242, re-checked on e6ea6071. Only the residual gaps
that are real on this base are pinned here."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from claude_sessions import agentnudge_hook, codex


def test_suggest_keyword_previews_are_length_bounded():
    long_word = 'deploy' + 'x' * 4000
    agents = [{'name': 'Deployer', 'keywords': [long_word, 'deploy']}]
    prompt = 'please %s and deploy now' % long_word
    hits = agentnudge_hook.suggest(prompt, agents)
    assert hits
    for word in hits[0][2]:
        assert len(word) <= agentnudge_hook._NAME_MAX


def test_codex_sandbox_outside_the_codex_vocabulary_is_refused():
    with pytest.raises(RuntimeError):
        codex.launch_argv('codex.exe', 'new', {'sandbox': 'danger'}, '')
    with pytest.raises(RuntimeError):
        codex.launch_argv('codex.exe', 'new', {'sandbox': 'no-sandbox'}, '')


@pytest.mark.xfail(strict=True, reason=(
    'OWNER: add_dirs goes to --add-dir without _value; a dash-led or NUL value '
    'passes. Fixing it breaks tests/v1/unit/test_gaps27_cs_harnesses_a.py which '
    'pins add_dirs [\'-d e\'] verbatim. Recommendation: refuse add_dirs values '
    'through _value and update that pin to expect the refusal.'))
def test_codex_add_dir_is_checked_like_a_session_id():
    with pytest.raises(RuntimeError):
        codex.launch_argv('codex.exe', 'new', {'add_dirs': ['-d']}, '')
