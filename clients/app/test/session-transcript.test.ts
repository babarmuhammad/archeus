// P22: a session's stored transcript is read page by page and exported in the
// browser; a transcript that is not there writes no file (Q458).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { readTranscript, transcriptMarkdown, transcriptNote } from '../src/state/transcript.ts';

const page = (offset: number, next: number | null, text: string, status = 'ok') => ({
  status, offset, next_offset: next, total: 2, omitted: 0,
  messages: status === 'ok' ? [{ role: 'user', text, cut: false }] : [],
});

test('every page is read, in order', async () => {
  const asked: string[] = [];
  const got = await readTranscript(async (_m, path) => {
    asked.push(path);
    return (path.includes('offset=1') ? page(1, null, 'second') : page(0, 1, 'first')) as never;
  }, 's1');
  assert.deepEqual(asked, ['/v1/sessions/s1/transcript?offset=0', '/v1/sessions/s1/transcript?offset=1']);
  assert.deepEqual(got.messages.map((m) => m.text), ['first', 'second']);
  assert.equal(got.status, 'ok');
});

test('the export says what was missing when it began, not what was dropped after', async () => {
  const got = await readTranscript(async (_m, path) =>
    (path.includes('offset=1') ? { ...page(1, null, 'second'), omitted: 9 } : { ...page(0, 1, 'first'), omitted: 4 }) as never, 's1');
  assert.equal(got.omitted, 4);
});

test('a transcript that goes while it is read is gone, not half a file', async () => {
  const got = await readTranscript(async (_m, path) =>
    (path.includes('offset=1') ? page(1, null, '', 'gone') : page(0, 1, 'first')) as never, 's1');
  assert.equal(got.status, 'gone');
  assert.deepEqual(got.messages, []);
});

test('the Markdown keeps untrusted text inside a fence it cannot close', () => {
  const md = transcriptMarkdown('My session', { omitted: 3, messages: [
    { role: 'user', text: '<img src=x>\n```\n````\n# not a heading', cut: false },
    { role: 'assistant', text: 'done', cut: true },
  ] });
  assert.match(md, /^# My session\n/);
  assert.match(md, /3 earlier messages are not included/);
  assert.match(md, /## You\n\n`````text\n<img src=x>\n```\n````\n# not a heading\n`````\n/);
  assert.match(md, /## Assistant\n\n```text\ndone\n```\n\n\(This message was cut\.\)/);
});

test('each state has its words', () => {
  assert.match(transcriptNote('gone'), /gone/);
  for (const s of ['none', 'unreadable', 'too_large'] as const) assert.ok(transcriptNote(s));
});

const view = readFileSync(new URL('../src/surfaces/SessionRecord.tsx', import.meta.url), 'utf8');

test('the transcript is rendered as text, and a session that is not ok is not downloaded', () => {
  assert.doesNotMatch(view, /dangerouslySetInnerHTML|innerHTML/);
  assert.match(view, /if \(got\.status === 'ok'\) download\(/);
});
