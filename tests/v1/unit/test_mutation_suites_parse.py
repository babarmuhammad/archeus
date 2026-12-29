"""Every mutant of every phase suite parses — and type-checks, for an SPA source —
once applied (p18-design-gate §22.1 F7, §22.2.1).

A mutant that does not parse fails every test that loads it, whatever that test
asserts, so a runner counting it as killed reports an invariant as guarded when
nothing checked it (P18's M17 was such a mutant). `mutate_p11._apply` refuses a
broken mutant before any run for the suites built on it (P11-P18); this gate
covers every suite, P8-P10's own engines included. TypeScript is checked only where
node and clients/app/node_modules exist (the Node-free test job checks Python)."""

import importlib
import os
import shutil
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import mutate_p11  # noqa: E402

SUITES = ['mutate_p%d' % n for n in range(8, 22)] + ['mutate_p19_5', 'mutate_ap1', 'mutate_t144', 'mutate_t1076'] + [
    'mutate_hardlink', 'mutate_mxc_job', 'mutate_mxc_ledger', 'mutate_mxc_native', 'mutate_mxc_w32', 'mutate_mxc_wire',
    'mutate_mxc_gen', 'mutate_origin_native', 'mutate_mxc_g', 'mutate_mxc_boundary',
    'mutate_mxc_verifier', 'mutate_mxc_lifecycle', 'mutate_mxc_seed', 'mutate_mxc_watchdog_host', 'mutate_mxc_policy',
    'mutate_mxc_broker', 'mutate_pv20_activate', 'mutate_planted', 'mutate_skillscan', 'mutate_fx16', 'mutate_r52',
    'mutate_r52_leaks', 'mutate_r52_b', 'mutate_r52_c', 'mutate_r52_d', 'mutate_r52_e', 'mutate_r52_f',
    'mutate_r52_g', 'mutate_r52_h', 'mutate_r52_i',
    'mutate_fx11', 'mutate_fx12b', 'mutate_fx14', 'mutate_fx15']
TS_OK = bool(shutil.which('node')) and os.path.isdir(
    os.path.join(ROOT, 'clients', 'app', 'node_modules', 'typescript'))


def _mutants(name):
    for m in importlib.import_module(name).MUTATIONS:
        if len(m) == 6:                                  # P8-P10: (id, what, rel, old, new, tests)
            yield m[0], [(m[2], m[3], m[4])]
        else:                                            # P11+: (id, what, edits, tests)
            yield m[0], m[2]


def _mutated(edits, eol=None):
    """*edits* applied as the engines apply them; *eol* re-ends every line of each
    file first, to stand in for a checkout with those line endings."""
    files = {}
    for rel, old, new in edits:
        if rel not in files:
            with open(os.path.join(ROOT, rel), encoding='utf-8', newline='') as f:
                files[rel] = f.read()
            if eol:
                files[rel] = files[rel].replace('\r\n', '\n').replace('\n', eol)
        old, new = mutate_p11.as_file(files[rel], old), mutate_p11.as_file(files[rel], new)
        assert files[rel].count(old) == 1, (rel, old)
        files[rel] = files[rel].replace(old, new)
    return files


@pytest.mark.parametrize('suite', SUITES)
def test_every_mutant_parses_once_applied(suite):
    broken, ts = [], []
    for mid, edits in _mutants(suite):
        for rel, text in _mutated(edits).items():
            if rel.endswith(('.ts', '.tsx')):
                if TS_OK:
                    ts.append((mid, rel, text))
                continue
            err = mutate_p11.parse_error(rel, text)
            if err:
                broken.append('%s %s: %s' % (mid, rel, err))
    # an SPA source is type-checked as the build would (noUnusedLocals included)
    for (mid, rel, _t), err in zip(ts, mutate_p11.ts_errors([(r, t) for _m, r, t in ts]) if ts else []):
        if err:
            broken.append('%s %s: %s' % (mid, rel, err))
    assert not broken, broken


@pytest.mark.parametrize('suite', SUITES)
def test_a_crlf_checkout_mutates_exactly_as_an_lf_one(suite):
    # Windows checks .sql/.ts out CRLF (autocrlf) and every anchor is written LF:
    # no multi-line anchor matched there, which turned every Windows job of CI run
    # 36637671060 red
    for mid, edits in _mutants(suite):
        lf, crlf = _mutated(edits, '\n'), _mutated(edits, '\r\n')
        assert crlf == {r: t.replace('\n', '\r\n') for r, t in lf.items()}, mid


def test_the_engine_keeps_a_crlf_files_endings(tmp_path):
    path = str(tmp_path / 'm.sql')
    src = 'CREATE TABLE t (\r\n  a INT\r\n);\r\nCREATE INDEX i ON t (a);\r\n'
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(src)
    out = mutate_p11._apply([(path, 'a INT\n);', 'a TEXT\n);')])
    assert out[path] == (src, src.replace('a INT\r\n', 'a TEXT\r\n'))


def test_a_broken_mutant_is_refused_before_it_can_count():
    assert mutate_p11.parse_error('x.py', 'if x:\n    pass\nelse y\n')
    assert mutate_p11.parse_error('x.py', 'if x:\n    pass\n') is None
    assert mutate_p11.parse_error('x.json', '{"a": 1,}')
    if TS_OK:
        # P18's M17 as first written: the `if` replaced, its `else` left dangling
        assert mutate_p11.parse_error('loop.ts', 'function f() {\n  g();\n  else h();\n}\n')
        assert mutate_p11.parse_error('loop.ts', 'function f(): void {\n  g();\n}\n') is None
        assert mutate_p11.parse_error('v.tsx', 'const a = <div>{x}</div>;\n') is None
        assert mutate_p11.parse_error('v.tsx', 'const a = <div>{x}</span>;\n')
        # an SPA source must also type-check as the build does: an import left unused
        loop = os.path.join('clients', 'app', 'src', 'graph', 'loop.ts')
        src = open(os.path.join(ROOT, loop), encoding='utf-8').read()
        assert mutate_p11.parse_error(loop, src) is None
        assert 'never read' in mutate_p11.parse_error(loop, 'const unused = 1;\n' + src)
