"""R52 owner question 120 and its follow-up from 122: a hand-edited non-finite
headless_budget_usd in archeus.json.

json.load accepts a bare NaN, so the value reaches budget_args unchanged. budget_args
then passes no --max-budget-usd, which reads as no cap. Separately, once write_json_atomic
refuses non-finite numbers, every settings save that rewrites the file raises ValueError.
Both probes are strict xfails until the owner answers.
"""

import pytest

from claude_sessions import config as _c
from claude_sessions import llmcall
from harness import Sandbox


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/llmcall.py budget_args: a NaN headless_budget_usd passes no "
    "--max-budget-usd, so the billed call runs unbounded; owner question 120"))
def test_a_nan_budget_cap_in_settings_still_passes_a_budget_argument(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    with open(_c.settings_file, 'w', encoding='utf-8') as f:
        f.write('{"headless_budget_usd": NaN}')
    assert '--max-budget-usd' in llmcall.budget_args()


@pytest.mark.xfail(strict=True, reason=(
    "claude_sessions/config.py save_settings: a hand-edited NaN cap makes write_json_atomic "
    "raise ValueError on every settings save; a clean refusal (False) is expected; owner "
    "question 122 follow-up"))
def test_a_settings_save_with_a_nan_cap_is_refused_cleanly(monkeypatch, tmp_path):
    Sandbox(monkeypatch, tmp_path)
    with open(_c.settings_file, 'w', encoding='utf-8') as f:
        f.write('{"headless_budget_usd": NaN, "keep": 1}')
    assert _c.save_settings(_c.load_settings()) is False
    with open(_c.settings_file, encoding='utf-8') as f:
        assert f.read() == '{"headless_budget_usd": NaN, "keep": 1}'
