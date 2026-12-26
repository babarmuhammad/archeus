"""pv20-fyq470 (T-2295 F3): the review tab says "No issues found" when the review
never ran (git diff failed, or the job errored). drawReview() is run in node with
the DOM stubbed; the state it draws is what runReview's onDone leaves in REVIEW.
"""
import json
import os
import shutil
import subprocess

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_JS = os.path.join(ROOT, 'claude_sessions', 'web', 'app.js')

NEEDS_NODE = pytest.mark.skipif(shutil.which('node') is None, reason='node not available')

_HARNESS = r"""
const fs = require('fs');
const src = fs.readFileSync(process.argv.at(-2), 'utf8');
const state = JSON.parse(process.argv.at(-1));
const start = src.indexOf('let REVIEW=null;');
const end = src.indexOf('function runReview(');
let body = src.slice(start, end).replace('let REVIEW=null;', 'let REVIEW=' + JSON.stringify(state) + ';');
let html = '';
const draw = new Function('esc', 'ic', 'shellNow', body + '\nreturn drawReview;');
draw((x) => String(x), () => '', (h) => { html = h; })();
process.stdout.write(JSON.stringify({ html }));
"""


def _draw(state):
    proc = subprocess.run(['node', '-', APP_JS, json.dumps(state)], input=_HARNESS,
                          capture_output=True, text=True, timeout=60, encoding='utf-8')
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)['html']


@NEEDS_NODE
def test_failed_review_is_not_reported_as_no_issues():
    html = _draw({'findings': [], 'empty': False, 'failed': True, 'raw_count': 0, 'min': 80})
    assert 'No issues found' not in html
    assert 'could not run' in html


@NEEDS_NODE
def test_clean_review_still_reports_no_issues():
    html = _draw({'findings': [], 'empty': False, 'raw_count': 0, 'min': 80})
    assert 'No issues found above 80% confidence' in html
