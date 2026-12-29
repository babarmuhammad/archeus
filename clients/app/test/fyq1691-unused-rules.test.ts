// fyq1691 (Q430): the rules view names the ALLOW rules nobody used for 30 days and retires them
// in one action. The words are the TUI's (tests/test_fyq1691_unused_rules.py).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { lastUse, unusedRules } from '../src/state/policy.ts';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const section = control.slice(control.indexOf('function UnusedRules('), control.indexOf('function Simulate()'));

test('only the rules Core calls unused are listed', () => {
  const rules = [{ id: 'a', unused: true }, { id: 'b', unused: false }, { id: 'c' }];
  assert.deepEqual(unusedRules(rules).map((r) => r.id), ['a']);
  assert.deepEqual(unusedRules([{ id: 'b', unused: false }]), []);
});

test('a last use is a date, or never', () => {
  assert.equal(lastUse(null), 'never');
  assert.equal(lastUse('2026-09-01T10:00:00.000Z'), '2026-09-01');
});

test('the section is absent with nothing unused, else counts them and retires those ids after a confirm', () => {
  assert.match(section, /if \(!unused\.length\) return null;/);
  assert.match(section, /title=\{`Not used for 30 days · \$\{unused\.length\}`\}/);
  assert.match(section, /label=\{`Retire all \$\{unused\.length\}`\}/);
  assert.match(section, /scope="admin"/);
  assert.match(section, /confirm="Retire these rules: the policy stops applying them\."/);
  assert.match(section, /api\.retireUnusedRules\(send\(\), \{ rule_ids: unused\.map\(\(r\) => r\.id\)/);
  assert.match(section, /last used: \{lastUse\(r\.last_used_at\)\}/);
});
