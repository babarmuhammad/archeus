"""OWNER pins (T-9346 F3, T-9348 F2): what the suite should check once the owner rules.
Each is a strict xfail: the pinned tests named in the reason assert the current behaviour."""

import pytest

from archeus.core.execution import origin
from archeus.core.knowledge import passes
from archeus.core.routing import usage


@pytest.mark.xfail(strict=True, reason='OWNER: tests/test_fyq345_codex14.py::test_classify_counts_rename_copy_and_type_change_and_skips_blank_lines pins repo 8 for R a in a seed of 10 (a rename does not reduce repo)')
def test_a_renamed_seeded_file_is_not_counted_as_left_alone():
    got = origin.classify(['R seed.txt -> renamed.txt'], 1)
    assert got['origin']['repo'] == 0


@pytest.mark.xfail(strict=True, reason='OWNER: tests/v1/unit/test_gaps27_knowledge_a.py::'
                   'test_only_a_supersede_without_a_title_is_a_problem pins title-only')
def test_a_supersede_with_an_empty_text_is_refused():
    assert passes.check_consolidation({'items': [
        {'id': 'a', 'verdict': 'supersede', 'title': 'Fixed', 'text': ''}]}) == [
        'items[0]: a supersede has no text']


@pytest.mark.xfail(strict=True, reason='OWNER: tests/v1/integration/test_spawn_breaker.py '
                   'scripts a 100 % window for harness_id="other" with no home_ref')
def test_the_scripted_usage_feed_answers_nothing_for_a_non_claude_account():
    feed = usage.FakeUsageFeed()
    feed.set('a', '5h', 100)
    assert feed.read({'id': 'a', 'harness_id': 'other'}) is None
