// fyq256 (owner answer 103, round 52): an account with no ResourcePolicy row arrives with
// resource_policy null. The generated type says so, and the Accounts view guards it.
// Source-shape probes: the Control surface has no DOM harness in clients/app.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const generated = readFileSync(new URL('../src/api/generated.ts', import.meta.url), 'utf8');
const accounts = control.slice(control.indexOf('<Section title="Accounts">'), control.indexOf('{/* P20 D6'));

test('the generated Account type admits a null resource_policy', () => {
  assert.match(generated, /resource_policy: ResourcePolicy \| null;/);
});

test('the Accounts view reads the policy fields only inside a null check', () => {
  assert.match(accounts, /x\.resource_policy \? \(\s*<KV/, 'the policy rows only render when a policy exists');
});

test('an account with no policy shows the missing-policy state the owner chose', () => {
  assert.match(accounts, /policy_missing|no resource policy/i);
  assert.match(accounts, /stays out of routing/);
});

test('PolicyForm is only mounted for an account that has a policy', () => {
  assert.match(accounts, /x\.resource_policy \? <PolicyForm a=\{x\} \/> : null/);
});
