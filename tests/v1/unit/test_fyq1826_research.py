"""fyq1826: four corrections after the research round of 26 December 2026."""

from archeus.core.planning import validate
from archeus.core.routing import router as R
from archeus.harnesses.claude_code.adapter import ClaudeCodeAdapter


def test_claude_code_offers_every_level_its_flag_takes_and_no_automatic_choice_passes_high():
    offered = ClaudeCodeAdapter().capabilities().efforts
    assert offered == R.EFFORTS == ('low', 'medium', 'high', 'xhigh', 'max')
    assert {e for pair in validate.EFFORT_BY_KIND.values() for e in pair} <= set(R.EFFORTS[:3])
    # a model without the level takes the nearest lower one (Opus 4.6: no xhigh)
    assert R.fit('xhigh', ('low', 'medium', 'high', 'max')) == 'high'
