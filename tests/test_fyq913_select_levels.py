"""fyq913: select() reads its levels argument once, so a one-shot iterator gives the same levels."""
from archeus.core.context import assemble


def test_select_accepts_a_one_shot_iterator_of_levels():
    gathered = {'query': 'q', 'candidates': [], 'excluded': [], 'missing_information': [], 'as_of_at': None}
    levels = assemble.P.LEVELS
    assert assemble.select(gathered, levels=iter(levels))['levels'] == \
        assemble.select(gathered, levels=tuple(levels))['levels']
