// Server-supplied state, kind and reason names are looked up in plain-object
// tables: a name such as `constructor` must take the same fallback as any
// unknown name, never an Object.prototype member.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { attentionLabel, badge, ended, offers, present } from '../src/state/present.ts';
import { chipText } from '../src/state/chips.ts';
import { inventoryLines } from '../src/state/present.ts';

const INHERITED = ['constructor', '__proto__', 'toString'];
const read = (p: string) => readFileSync(new URL(p, import.meta.url), 'utf8');

test('present gives an unknown look for an inherited state name', () => {
  for (const state of INHERITED) {
    const look = present('mission', state);
    assert.equal(look.cls, 'neutral', state);
    assert.equal(look.label, state, state);
    assert.equal(typeof look.glyph, 'string', state);
    assert.deepEqual(badge('mission', state).label, state, state);
  }
});

test('offers and ended treat an inherited state name as unknown', () => {
  for (const state of INHERITED) {
    assert.equal(offers('mission', state, 'cancel'), false, state);
    assert.equal(ended('mission', state), ended('mission', 'no_such_state'), state);
  }
});

test('attentionLabel falls back to the kind for an inherited kind name', () => {
  for (const kind of INHERITED) assert.equal(attentionLabel({ kind, reason_code: 'x' }), kind, kind);
});

test('chipText ignores an inherited decision name', () => {
  for (const decision of INHERITED)
    assert.equal(chipText({ action_class: 'read', label: 'a file', decision, seq: 1 }), chipText({ action_class: 'read', label: 'a file', decision: 'allow', seq: 1 }), decision);
});

test('inventoryLines shows an inherited type or status name as itself', () => {
  for (const name of INHERITED) {
    const text = inventoryLines({
      items: [{ source: 'user', type: name, name: 'x', status: name }],
    }).map((r) => r.join(' ')).join('\n');
    assert.doesNotMatch(text, /function|native code/, name);
    assert.ok(text.includes(name), name);
  }
});

test('the views read an inherited tier, headline or link name through own-key checks', () => {
  assert.match(read('../src/components/Relations.tsx'), /Object\.hasOwn\(TIER_WORD, e\.tier\)/);
  assert.match(read('../src/surfaces/Now.tsx'), /Object\.hasOwn\(HEADLINE, h\)/);
  assert.match(read('../src/surfaces/Attention.tsx'), /Object\.hasOwn\(LINK, item\.kind\)/);
  assert.match(read('../src/surfaces/Control.tsx'), /Object\.hasOwn\(LINK, i\.kind\)/);
  assert.match(read('../src/graph/encoding.ts'), /Object\.hasOwn\(ENCODING, kind\) \? ENCODING\[kind\] : undefined/);
});

test('the reference table lookups in ui.tsx take an own key only', () => {
  const ui = read('../src/components/ui.tsx');
  assert.match(ui, /Object\.hasOwn\(NAMED, kind\) \? NAMED\[kind\] : undefined/);
  assert.equal(ui.match(/Object\.hasOwn\(NAMED, kind\)/g)?.length, 2);
});
