// T-153 S10: the composer's slash menu. The rows a typed "/" shows, the text a
// pick leaves, and the command tag a send carries are pure (data/slash.ts); the
// view and the keys sit in surfaces/Now.tsx, pinned here by their source.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { commandBody, pickRow, slashPrefix, slashRows, stepActive } from '../src/data/slash.ts';
import type { Command } from '../src/api/generated.ts';
import { KEYS } from '../src/nav/keys.ts';

const cmd = (over: Partial<Command> & { name: string }): Command => ({
  aliases: [],
  class: 'READ',
  args: '',
  description: { en: `${over.name} description`, it: '' },
  available: true,
  reason: '',
  ...over,
});
const catalogue: Command[] = [
  cmd({ name: 'start', class: 'PROPOSE', available: false, reason: 'Needs the control scope.' }),
  cmd({ name: 'status' }),
  cmd({ name: 'mission', aliases: ['missione'], class: 'CREATE' }),
  cmd({ name: 'idea', class: 'CREATE' }),
];
const read = (p: string) => readFileSync(new URL(`../src/${p}`, import.meta.url), 'utf8');

test('a typed name filters the rows by name prefix and by alias', () => {
  assert.deepEqual(slashRows(catalogue, 'st').map((c) => c.name), ['start', 'status']);
  assert.deepEqual(slashRows(catalogue, 'missi').map((c) => c.name), ['mission']);
  assert.deepEqual(slashRows(catalogue, '').map((c) => c.name), ['start', 'status', 'mission', 'idea']);
  assert.deepEqual(slashRows(catalogue, 'zz'), []);
});

test('the menu opens on "/" and follows the name until a space; "//" never opens it', () => {
  assert.equal(slashPrefix('/'), '');
  assert.equal(slashPrefix('/MIS'), 'mis');
  assert.equal(slashPrefix('/start m'), null);
  assert.equal(slashPrefix('//idea x'), null);
  assert.equal(slashPrefix('idea'), null);
  assert.equal(slashPrefix(' /idea'), null);
});

test('a disabled row cannot be picked and arrow keys skip it', () => {
  const rows = slashRows(catalogue, '');
  assert.equal(pickRow(rows[0]), null, 'unavailable start is not picked');
  assert.equal(pickRow(rows[2]), '/mission ', 'an available row fills "/name "');
  assert.equal(stepActive(rows, 1, -1), 1, 'up stops at the first available row');
  assert.equal(stepActive(rows, 1, 1), 2, 'down skips nothing available');
  assert.equal(stepActive(rows, 3, 1), 3, 'down holds at the last row');
});

test('the command tag is sent only for a row that was picked and not edited since', () => {
  const picked = { name: 'mission', text: '/mission ' };
  assert.deepEqual(commandBody(picked, '/mission ', 'k1'), { command: { name: 'mission', command_id: 'k1' } });
  assert.deepEqual(commandBody(picked, '/mission x', 'k1'), {}, 'edited text carries no tag');
  assert.deepEqual(commandBody(null, '/mission ', 'k1'), {}, 'typed by hand carries no tag');
});

test('the composer wires the menu: listbox, aria-activedescendant, keys, one list fetch, the tag', () => {
  const now = read('surfaces/Now.tsx');
  const css = read('styles/app.css');
  assert.match(now, /useRead<CommandList>\(paths\.listCommands\(\)\)/);
  assert.match(now, /role="listbox"/);
  assert.match(now, /aria-activedescendant=/);
  assert.match(now, /aria-expanded=/);
  assert.match(now, /pressed\('composer', e\.key\)/);
  assert.deepEqual(Object.values(KEYS.composer).flatMap((b) => b.keys), ['ArrowDown', 'ArrowUp', 'Enter', 'Escape']);
  for (const what of ['next', 'previous', 'pick', 'dismiss']) assert.match(now, new RegExp(`what === '${what}'`));
  assert.match(now, /api\.postMessage\(send\(\), conversation, \{ text, idempotency_key: key, \.\.\.commandBody\(/);
  assert.match(css, /\.slash-row\s*\{[^}]*min-height:\s*48px/);
  assert.match(css, /@media \(prefers-reduced-motion: reduce\)/);
});

test('the active slash row carries the same inset focus ring as the hits list', () => {
  const css = read('styles/app.css');
  assert.match(css, /\.slash-row\.on\s*\{[^}]*box-shadow:\s*inset 0 0 0 2px var\(--focus\);/);
  assert.match(css, /\.hits \[aria-selected='true'\]\s*\{[^}]*box-shadow:\s*inset 0 0 0 2px var\(--focus\);/);
});
