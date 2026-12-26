// fyq1021 (T-2538 F5), OWNER: ChatAsk never reads its mission, so a cancel or resume button stays
// live after the mission moved on. Recommendation: mirror ChatStop (useRead the mission, disable
// with a "This mission is ..." hint). Left as a todo because the fix adds a read and disables
// buttons a user sees today; the owner decides the shape.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
const chatAsk = now.slice(now.indexOf('function ChatAsk'), now.indexOf('/** `why`'));

test('OWNER: the cancel and resume card reads its mission before offering the button', { todo: 'OWNER: ChatAsk has no liveness check (T-2538 F5)' }, () => {
  assert.match(chatAsk, /useRead<Mission>\(paths\.getMission\(id\)\)/);
});
