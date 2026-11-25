// A change card saves a policy only for the command names Core sends (setResourcePolicy
// and setMissionResources). Any other name gets an inert line, never an admin write.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
const chatChange = now.slice(now.indexOf('function ChatChange'), now.indexOf('function LiveMission'));

test('Save policy is shown only for the setResourcePolicy command', () => {
  assert.match(chatChange, /card\.command\.name === 'setResourcePolicy' \? \(\s*<div className="row">\s*<ActionButton label="Save policy"/);
});

test('an unknown change command gets a hint line and no button', () => {
  const fallback = chatChange.slice(chatChange.lastIndexOf(') : ('));
  assert.match(fallback, /<p className="hint">This change cannot be saved here: its command is unknown\.<\/p>/);
  assert.doesNotMatch(fallback, /ActionButton/);
});
