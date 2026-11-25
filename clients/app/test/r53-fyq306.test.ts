// pv20-fyq306 (round 53, Qwen triage T-9028 / T-9029): project paths stay in
// Details; a retried message keeps its key only for the same text; Mark passed
// asks first and reads the verification; a change card is saved only for its
// own mission. Source-shape probes for the surfaces: clients/app has no DOM harness.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { technical } from '../src/state/present.ts';

const bar = readFileSync(new URL('../src/surfaces/CommandBar.tsx', import.meta.url), 'utf8');
const attention = readFileSync(new URL('../src/surfaces/Attention.tsx', import.meta.url), 'utf8');
const now = readFileSync(new URL('../src/surfaces/Now.tsx', import.meta.url), 'utf8');
const tell = bar.slice(bar.indexOf('async function tell()'), bar.indexOf('return (', bar.indexOf('async function tell()')));
const verification = attention.slice(attention.indexOf('function VerificationDecision('), attention.indexOf('function KnowledgeProposal('));
const change = now.slice(now.indexOf('function ChatChange('), now.indexOf('function LiveMission('));

test('a project path and its roots are technical: they sit in Details, not the default view', () => {
  const [clean, tech] = technical({ name: 'Archeus', root_paths: ['/work/a'], path: '/work/a', cwd: '/work/a' });
  assert.equal(JSON.stringify(clean).includes('/work/a'), false, 'no path in the readable half');
  assert.ok(tech.some(([, v]) => v.includes('/work/a')), 'the path is still in Details');
});

test('a message keeps its key only for an identical retry; changed text gets a new key', () => {
  assert.doesNotMatch(tell, /keyAfter\(tellKey/, 'the key is no longer carried over whatever the text');
  assert.match(tell, /tellKey\.current\?\.text === sent \? tellKey\.current\.key : newKey\(\)/);
  assert.match(tell, /tellKey\.current = outcome === 'network' \? \{ key, text: sent \} : null;/);
});

test('Mark passed reads the verification fresh and asks for a confirmation before it sends', () => {
  assert.match(verification, /useRead<\{ state: string \}>\(paths\.getVerification\(item\.ref\.id\)\)/);
  const passed = verification.slice(verification.indexOf('label="Mark passed"'), verification.indexOf('label="Mark failed"'));
  assert.match(passed, /disabled=\{[^}]*AWAITING_HUMAN/, 'gated on the fresh state');
  assert.match(passed, /confirm="/, 'asks before it sends');
});

test('a change card is saved only for its own mission, and not while the mission is unread', () => {
  const gate = change.slice(0, change.indexOf('<ActionButton'));
  assert.match(gate, /card\.command\.id !== card\.ref\.id/, 'a card naming another mission is refused');
  assert.match(gate, /card\.scope === 'mission' && !m\.data/, 'an unreadable mission is unknown, not current');
});
