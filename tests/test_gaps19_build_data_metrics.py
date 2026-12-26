"""Drift guard between www/lib/build-data.ts and docs/dashboard.md.

Text-level only: markdown-it is not installed for www/, so the node reader cannot
run here and parseMetrics is not exercised. Every label the reader asks for must
still be a row label in the dashboard, or that metric would show a dash silently.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD_DATA = ROOT / 'www' / 'lib' / 'build-data.ts'
DASHBOARD = ROOT / 'docs' / 'dashboard.md'

EXPECTED_LABELS = {
    'Version in this repository', 'Published on PyPI', 'Releases to date',
    'Stars', 'Forks', 'Tests', 'Python files', 'Lines of Python', 'Commits',
    'Documentation pages',
}


def test_every_label_parseMetrics_asks_for_is_in_the_dashboard():
    source = BUILD_DATA.read_text(encoding='utf-8')
    labels = set(re.findall(r"cell\('([^']+)'\)", source))
    assert labels == EXPECTED_LABELS

    dashboard = DASHBOARD.read_text(encoding='utf-8')
    missing = sorted(
        label for label in labels
        if not re.search(r'^\|\s*%s\s*\|' % re.escape(label), dashboard,
                         re.M | re.I))
    assert missing == []
