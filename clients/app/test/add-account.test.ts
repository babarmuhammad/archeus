// Connecting an account from the Accounts screen: the one route, loopback only, the login
// result in the shared words, and a second look once the login is made.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { accountAdded, accountForm } from '../src/state/present.ts';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const form = control.slice(control.indexOf('function AddAccount'), control.indexOf('function PolicyForm'));

test('the form calls the register route, admin only, disabled with the reason when remote', () => {
  assert.match(form, /label="Add account"\s+scope="admin"/);
  assert.match(form, /api\.registerAccount\(send\(\)/);
  assert.match(form, /!local \? 'An account can only be added on the computer running Archeus\.'/);
  assert.match(form, /home_ref: folder\.trim\(\) \|\| null/);
});

test('an account with no login can be checked again', () => {
  assert.match(control, /label="Check login again"\s+scope="admin"/);
  assert.match(control, /api\.setAccountState\(send\(\), \w+\.id, \{ enabled: true, expected_version: \w+\.version/);
});

test('the folder is checked before it is sent, and pi needs one', () => {
  assert.equal(accountForm('claude_code', 'subscription_oauth', '').why, null);
  assert.match(accountForm('claude_code', 'subscription_oauth', '~/x').why!, /full path/);
  assert.match(accountForm('pi', 'api_key', '').why!, /needs the full path/);
});

test('the login steps quote the folder for each shell', () => {
  const { steps } = accountAdded('claude_code', 'subscription_oauth', 'UNAUTHENTICATED', "/a/o'b");
  assert.equal(steps[0], "Run: CLAUDE_CONFIG_DIR='/a/o'\\''b' claude");
  const windows = accountAdded('claude_code', 'subscription_oauth', 'UNAUTHENTICATED', "D:\\a\\o'b");
  assert.equal(windows.steps[0], "Run in PowerShell: $env:CLAUDE_CONFIG_DIR = 'D:\\a\\o''b'; claude");
  assert.deepEqual(accountAdded('claude_code', 'api_key', 'UNAUTHENTICATED', '').steps, []);
});
