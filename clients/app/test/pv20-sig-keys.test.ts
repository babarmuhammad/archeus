// pv20: a command button keeps its idempotency key across a network retry only
// while the typed input behind it is unchanged (components/ui.tsx ActionButton,
// sig). Each typed command passes its input as sig; a key is kept per payload, so
// the retry of an earlier payload reuses its own key after another payload ran.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8');
// the source of one ActionButton: from its label to the self-closing end of its element
const button = (src: string, label: string) => {
  const start = src.indexOf(`label="${label}"`);
  assert.notEqual(start, -1, `no ActionButton labelled ${label}`);
  return src.slice(start, src.indexOf('/>', start));
};

test('Reject on a mission review reuses its key only for the same note (sig={note})', () => {
  assert.match(button(read('surfaces/Mission.tsx'), 'Reject'), /sig=\{note\}/);
});

test('the composer Send is keyed by its text and picked tag (sig={sendSig(picked, text)})', () => {
  assert.match(button(read('surfaces/Now.tsx'), 'Send'), /sig=\{sendSig\(picked, text\)\}/);
});

test('Create project is keyed by its name and root path', () => {
  assert.match(button(read('surfaces/World.tsx'), 'Create project'), /sig=\{tupleKey\(name, path\)\}/);
});

test('Declare constraint is keyed by its statement (sig={text})', () => {
  assert.match(button(read('surfaces/World.tsx'), 'Declare'), /sig=\{text\}/);
});

test('Hand off is keyed by every typed or chosen field of its body', () => {
  assert.match(button(read('surfaces/Control.tsx'), 'Hand off'), /sig=\{tupleKey\(x\.id, harness, account, model, reason, mode\)\}/);
});

test('ActionButton keeps one key per payload, not only for the last press', () => {
  const ui = read('components/ui.tsx');
  assert.doesNotMatch(ui, /keySig/);
  assert.match(ui, /useRef\(new Map<string \| undefined, string>\(\)\)/);
});
