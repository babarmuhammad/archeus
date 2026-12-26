// A cancel or resume ask (T-151 G6) is confirmed by its own word through the
// chat confirm the stop card uses, and the stop card keeps its word.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
const chatAsk = now.slice(now.indexOf('function ChatAsk'), now.indexOf('/** `why`'));

test('cancel and resume cards route to ChatAsk, and the stop card still routes to ChatStop', () => {
  assert.match(now, /\(type === 'cancel' \|\| type === 'resume'\) && kind === 'mission'\) return <ChatAsk/);
  assert.match(now, /type === 'pause' && kind === 'mission'\) return <ChatAsk/);
  assert.match(now, /type === 'stop' && kind === 'mission'\) return <ChatStop/);
});

test('each button posts its own literal word with the card message as the confirmation', () => {
  for (const [label, word] of [['Cancel mission', 'cancel'], ['Pause mission', 'pause'], ['Resume mission', 'resume']]) {
    assert.match(chatAsk, new RegExp(`label="${label}"[^\n]*api\\.postMessage\\(send\\(\\), conversation, \\{ text: '${word}', confirm: \\{ message_id: message \\}, (?:step_up: [^}]*, )?idempotency_key: key \\}\\)`));
  }
});
