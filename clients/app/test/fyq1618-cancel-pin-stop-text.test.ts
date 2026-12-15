// fyq1618 (Codex delta56): a paired PIN client's cancel card collects the step-up PIN and sends
// it with the confirmation (Core refuses a paired cancel without it, fyq1601 / Q139); the stop
// card says a stopped mission is paused with its work kept (Q332), not cancelled.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
const chatAsk = now.slice(now.indexOf('function ChatAsk'), now.indexOf('/** `why`'));
const chatStop = now.slice(now.indexOf('function ChatStop'), now.indexOf('/** A `cancel`, `pause`'));

test('the cancel card reads the client step-up capability and collects a PIN only on a pin client', () => {
  assert.match(chatAsk, /useRead<Sync>\(paths\.sync\(\)\)/);
  assert.match(chatAsk, /const needsPin = type === 'cancel' && capability === 'pin';/);
  assert.match(chatAsk, /stepUpBlocked\(capability, pin\)/);
  assert.match(chatAsk, /type="password"[^\n]*value=\{pin\}/);
});

test('the cancel button sends the PIN with the confirmation and keeps its scope and confirm', () => {
  assert.match(
    chatAsk,
    /label="Cancel mission" scope="control" kind="danger" disabled=\{cancelClosed\} sig=\{needsPin \? pin : undefined\} run=\{\(key\) => api\.postMessage\(send\(\), conversation, \{ text: 'cancel', confirm: \{ message_id: message \}, step_up: needsPin \? pin : undefined, idempotency_key: key \}\)\}/,
  );
});

test('pause and resume cards keep their own buttons and send no PIN', () => {
  assert.match(chatAsk, /label="Pause mission"[^\n]*text: 'pause', confirm: \{ message_id: message \}, idempotency_key: key \}\)/);
  assert.match(chatAsk, /label="Resume mission"[^\n]*text: 'resume', confirm: \{ message_id: message \}, idempotency_key: key \}\)/);
});

test('the stop card says the mission is paused with its work kept and that resume continues it', () => {
  assert.doesNotMatch(now, /then cancel/);
  assert.doesNotMatch(now, /does not come back/);
  assert.match(chatStop, /it is paused and its work is kept\. Saying resume continues it\./);
  assert.match(chatStop, /resume/);
  assert.match(now, /pauses it; Core does it in the confirming turn/);
});
