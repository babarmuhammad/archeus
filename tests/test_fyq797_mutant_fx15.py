"""Every test id that mutate_fx15.py names exists (T-2435 #2): a missing id makes pytest exit 4 and the gate fail."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = (ROOT / 'tools' / 'mutate_fx15.py').read_text(encoding='utf-8')


def test_every_test_id_named_by_fx15_is_defined():
    names = re.findall(r"A \+ '(test_\w+)'", TOOL)
    assert names
    body = (ROOT / 'tests' / 'v1' / 'unit' / 'test_pv20_activate.py').read_text(encoding='utf-8')
    missing = [n for n in names if f'def {n}(' not in body]
    assert missing == []
