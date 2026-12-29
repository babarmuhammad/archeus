"""fyq1545 (Qwen T-2749 F9): every stop reason Core can record has its own label in the client,
so a stopped execution never shows the bare 'stopped' for a reason Core knows."""
import pathlib
import re

from archeus.core.domain import entities

PRESENT = pathlib.Path(__file__).resolve().parents[3] / 'clients' / 'app' / 'src' / 'state' / 'present.ts'


def test_every_core_stop_reason_has_a_client_label():
    text = PRESENT.read_text(encoding='utf-8')
    block = re.search(r'const STOPPED: Record<string, string> = \{(.*?)\n\};', text, re.S).group(1)
    labelled = set(re.findall(r'^\s+(\w+):', block, re.M))
    assert sorted(set(entities.STOP_REASONS) - labelled) == []
