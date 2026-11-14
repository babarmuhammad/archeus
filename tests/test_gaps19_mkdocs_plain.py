"""Gap pins for tools/mkdocs_hooks.py plain-text answer builder (_plain and its
inline rules). Loaded by path, so mkdocs is not needed.
"""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location('mkhooks', ROOT / 'tools' / 'mkdocs_hooks.py')
mh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mh)


def test_code_span_text_kept_without_ticks():
    assert mh._plain('Set `stage: lite` first.') == 'Set stage: lite first.'


def test_image_removed_link_text_kept():
    assert mh._plain('![x](a.png) See [docs](d.md).') == 'See docs.'


def test_answer_cut_at_word_boundary_and_length_limit():
    long = ' '.join(['word'] * 400)
    out = mh._plain(long)
    assert out.endswith('…')
    assert len(out) <= mh.ANSWER_MAX
    assert long.startswith(out[:-1])
    assert long[len(out) - 1] == ' '
    assert mh._plain('x' * mh.ANSWER_MAX) == 'x' * mh.ANSWER_MAX
    assert mh._plain('a \n\n  b\t c') == 'a b c'


def test_fence_markers_go_command_stays():
    assert mh._plain('~~~\necho ok\n~~~') == 'echo ok'
    assert mh._plain('```\necho ok\n```') == 'echo ok'


def test_bullets_and_admonitions_stripped_text_kept():
    assert mh._plain('- a\n* b\n+ c\n!!! note\n=== "Tab"\ntext') == 'a b c text'


def test_front_matter_only_at_the_top():
    assert mh._strip_front_matter('---\ntitle: x\n---\nbody\n---\nrule') == 'body\n---\nrule'


@pytest.mark.xfail(strict=True, reason='tools/mkdocs_hooks.py:79 [*_`]{1,3} deletes every '
                   'underscore, so identifiers lose them; its own comment says emphasis, code spans')
def test_underscores_in_identifiers_survive():
    assert mh._plain('Set CLAUDE_CONFIG_DIR and MAX_THINKING_TOKENS.') == \
        'Set CLAUDE_CONFIG_DIR and MAX_THINKING_TOKENS.'


@pytest.mark.xfail(strict=True, reason='tools/mkdocs_hooks.py:78 attr_list rule eats braces inside '
                   'a fence, against the _plain docstring (lines 89-90): fences are unwrapped, not dropped')
def test_fenced_json_survives():
    assert mh._plain('Run this:\n\n```json\n{"hooks": {"a": 1}}\n```') == \
        'Run this: {"hooks": {"a": 1}}'


def test_empty_and_fence_only():
    assert mh._plain('') == ''
    assert mh._plain('```\necho ok\n```') == 'echo ok'
