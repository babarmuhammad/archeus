// A paired client's privileged refusal on the loopback Host (T-053 Q4-A) is
// not the local-only one: it names the remote connection it needs.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { explain } from '../src/data/commands.ts';

const LOCAL_ONLY = 'Only from the computer running Archeus.';

test('a paired client refused on the loopback Host is told it needs its remote connection', () => {
  const why = { why: 'a paired client does this through its remote host' };
  const text = explain({ status: 403, code: 'remote_host_required', detail: why });
  assert.equal(text, 'Only through the configured remote connection to Archeus.');
  assert.notEqual(text, LOCAL_ONLY);
});

test('a local-only refusal keeps its meaning', () => {
  assert.equal(explain({ status: 403, code: 'host_not_allowed', detail: {} }), LOCAL_ONLY);
});

// pv20-fyq491 (T-9217 F5): a retry after a network failure reuses the key only for the same
// typed input; an edited answer or note is another command and gets a new key.
const ui = readFileSync(new URL('../src/components/ui.tsx', import.meta.url), 'utf8');
const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');

test('ActionButton takes a new key when the typed input it was bound to changed', () => {
  assert.match(ui, /if \(sig !== keySig\.current\) \{\s*key\.current = action\(run\)\.key;/);
});

test('the Answer button is bound to the answer text', () => {
  assert.match(now, /<ActionButton label="Answer".*sig=\{answer\}/);
});

test('fyq510: ActionButton hands the outcome to onDone and report after the network classifier, not inside it', () => {
  const ok = ui.indexOf('onDone?.(out)');
  assert.ok(ok > ui.indexOf('const ce = e instanceof CoreError'), 'success callbacks run inside the try whose catch reports a network failure');
});
