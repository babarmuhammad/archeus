// fyq836 (delta61 #1): ActionButton hides its own error whenever `report` is set, so the
// approve card must show a reported failure itself. A wrong PIN, a refusal or a network
// failure clears the PIN and says why; a success clears the message.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const src = readFileSync(new URL('../src/surfaces/Attention.tsx', import.meta.url), 'utf8');

test('the approve report keeps a failed outcome visible, not only the PIN clear', () => {
  assert.match(src, /report=\{\(o\) => \{[\s\S]*?setPin\(''\)[\s\S]*?o\.ok[\s\S]*?o\.why[\s\S]*?\}\}/);
});

test('the approve card renders the reported failure with an alert role', () => {
  assert.match(src, /role="alert"[\s\S]*?\{approveSaid\}/);
});
