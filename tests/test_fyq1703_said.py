"""What a person wrote keeps its start when it is cut; an output keeps its end."""

import json

from archeus.core import recorded
from archeus.core.homes import Homes


def test_a_cut_note_keeps_its_start_and_a_cut_output_its_end():
    text = 'START ' + 'x' * 5000 + ' END'
    said, output = (json.loads(f(text, Homes([]), 100)) for f in (recorded.said, recorded.quoted))
    assert said.startswith('START') and 'END' not in said and 'cut by Archeus' in said
    assert output.endswith('END') and 'START' not in output
