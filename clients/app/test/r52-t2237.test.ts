// Client surface findings from the Qwen T-2237 review, checked against the code.
// A test marked todo is an open owner question (the fix is a product decision);
// the others fail until their one-guard fix lands.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const src = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8').replace(/\r\n/g, '\n');
const now = src('../src/surfaces/Now.tsx');
const mission = src('../src/surfaces/Mission.tsx');
const control = src('../src/surfaces/Control.tsx');

// the text of one top-level function: from its header to the next column-0 closing brace
const block = (text: string, head: string) => {
  const at = text.indexOf(head);
  assert.notEqual(at, -1, `${head} exists`);
  return text.slice(at, text.indexOf('\n}\n', at) + 2);
};

test('the stop card offers Emergency stop only once Core says it is armed (F1)', () => {
  assert.match(block(now, 'function ChatEstop()'), /st\.data\?\.armed === true \?/);
});

test('routing preferences open with the mission saved lists, not blank (F4)', () => {
  assert.match(block(mission, 'function ResourcePreferences('), /useState\(\(\) => \{[^]*?m\.resource_preferences/);
});

test('a session lineage is typed as the ids Core sends (F2)', () => {
  assert.match(control, /lineage\?: string\[\]/);
});

test('an account policy draft is not reset by every re-read (F10)', () => {
  const form = block(control, 'function PolicyForm(');
  assert.doesNotMatch(form, /useEffect\(\(\) => \{\s*setD\(start\(\)\);/);
  assert.match(form, /the policy changed underneath you, reload\?/);
  // the notice only when the new server policy differs from the draft: an own save leaves no notice
  assert.match(form, /setMoved\(serverDraft\(\) !== ownDraft\(\)\)/);
});
