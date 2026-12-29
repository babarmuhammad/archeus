// T-1564: the control sections, the inspector tabs per object kind and their
// labels (nav/table.ts 64-168). Pure data. The last probe reads the surfaces as
// text to check that every tab id they switch on has a label.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { CONTROL_SECTIONS, INSPECTOR_TABS, TAB_LABEL } from '../src/nav/table.ts';

const tabLists = Object.values(INSPECTOR_TABS);
const usedTabs = new Set(tabLists.flat());

test('the control sections are in the fixed order', () => {
  assert.deepEqual(
    CONTROL_SECTIONS.map((s) => s.id),
    ['autonomy', 'automations', 'resources', 'sessions', 'devices', 'instructions', 'usage', 'logs', 'appearance', 'help', 'about'],
  );
});

test('every control section has a unique id and a non-empty label', () => {
  const ids = CONTROL_SECTIONS.map((s) => s.id);
  assert.equal(new Set(ids).size, ids.length);
  for (const s of CONTROL_SECTIONS) assert.ok(s.label.length > 0, s.id);
});

test('the devices section is labelled Clients and keeps its id', () => {
  const devices = CONTROL_SECTIONS.find((s) => s.id === 'devices');
  assert.deepEqual(devices, { id: 'devices', label: 'Clients', blurb: 'Phones and computers paired with this one' });
});

test('the inspector has tabs for exactly the thirteen object kinds', () => {
  assert.deepEqual(Object.keys(INSPECTOR_TABS).sort(), [
    'approval', 'automation_run', 'context_package', 'execution', 'knowledge_item', 'mission',
    'plan', 'policy_decision', 'project', 'repository', 'route_decision', 'session', 'verification',
  ]);
});

test('the mission tabs keep the fixed section 6.1 order', () => {
  assert.deepEqual(INSPECTOR_TABS.mission, ['outcome', 'plan', 'now', 'evidence', 'why', 'timeline', 'trace', 'relations']);
});

test('no tab repeats inside a list, and relations is last wherever it appears', () => {
  let withRelations = 0;
  for (const list of tabLists) {
    assert.equal(new Set(list).size, list.length, list.join(','));
    if (list.includes('relations')) {
      withRelations++;
      assert.equal(list.at(-1), 'relations', list.join(','));
    }
  }
  assert.ok(withRelations > 0);
});

test('every tab in an inspector list has a label', () => {
  for (const id of usedTabs) assert.ok(Object.hasOwn(TAB_LABEL, id), id);
});

test('every label is used by at least one inspector list', () => {
  for (const key of Object.keys(TAB_LABEL)) assert.ok(usedTabs.has(key), key);
});

test('tab labels are unique and each is the id with its first letter upper-cased', () => {
  const labels = Object.values(TAB_LABEL);
  assert.equal(new Set(labels).size, labels.length);
  for (const [key, label] of Object.entries(TAB_LABEL)) assert.equal(label, key[0]!.toUpperCase() + key.slice(1), key);
});

test('every tab a surface switches on is a labelled tab', () => {
  const files = ['Inspector.tsx', 'Mission.tsx', 'Control.tsx', 'World.tsx'];
  const shown = new Set<string>();
  for (const f of files) {
    const text = readFileSync(new URL(`../src/surfaces/${f}`, import.meta.url), 'utf8');
    for (const m of text.matchAll(/current === '([a-z_]+)'/g)) shown.add(m[1]!);
  }
  assert.ok(shown.size > 0);
  for (const id of shown) assert.ok(Object.hasOwn(TAB_LABEL, id), id);
});
