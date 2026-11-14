// The edge-word table against its source (tokens/edges.json) and against the
// Core fields that name the edges (archeus/core/application/graph.py). The
// Core check is a text check: graph.py is read, never run.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { EDGE_WORDS } from '../src/graph/edgeWords.ts';
import { edgeWords } from '../src/graph/relations.ts';

const read = (rel: string) => readFileSync(fileURLToPath(new URL(rel, import.meta.url)), 'utf8');
const source = read('../src/graph/edgeWords.ts');
const tokens = JSON.parse(read('../tokens/edges.json'));
const graphPy = read('../../../archeus/core/application/graph.py');

const keysInSource = [...source.matchAll(/^  "([^"]+)": \[/gm)].map((m) => m[1]!);
const coreFields = new Set([...graphPy.matchAll(/_edge\(out, me, '([^']+)'/g)].map((m) => m[1]!));

test('the first entry is missions.project_id, with its two words', () => {
  assert.equal(Object.keys(EDGE_WORDS)[0], 'missions.project_id');
  assert.deepEqual(EDGE_WORDS['missions.project_id'], ['in project', 'mission']);
});

test('every entry is two non-empty words, and the two differ', () => {
  for (const [field, pair] of Object.entries(EDGE_WORDS)) {
    assert.equal(pair.length, 2, field);
    const [holder, named] = pair;
    assert.ok(holder && named, field);
    assert.notEqual(holder, named, field);
  }
});

test('every key is unique in the source text, so no duplicate literal key overwrites another', () => {
  assert.equal(new Set(keysInSource).size, keysInSource.length);
  assert.equal(keysInSource.length, Object.keys(EDGE_WORDS).length);
});

test('the two KnowledgeItem supersession entries are mirror images', () => {
  assert.deepEqual(EDGE_WORDS['KnowledgeItem.supersedes_id'], ['replaces', 'replaced by']);
  assert.deepEqual(EDGE_WORDS['KnowledgeItem.superseded_by_id'], ['replaced by', 'replaces']);
});

test('the handoff words are pinned for Execution and for sessions', () => {
  assert.deepEqual(EDGE_WORDS['Execution.handoff_from'], ['continues', 'continued by']);
  assert.deepEqual(EDGE_WORDS['sessions.handoff_from_session_id'], ['handed off from', 'handed off to']);
});

test('the table is exactly the words of tokens/edges.json', () => {
  assert.deepEqual(Object.keys(tokens), ['$comment', 'words']);
  assert.deepEqual(tokens.words, EDGE_WORDS);
});

test('every key names a field Core emits, and every field Core emits has words', () => {
  for (const key of Object.keys(EDGE_WORDS)) {
    assert.ok(graphPy.includes(`'${key}'`), key);
  }
  assert.deepEqual([...coreFields].filter((f) => !(f in EDGE_WORDS)), []);
  assert.deepEqual(Object.keys(EDGE_WORDS).filter((k) => !coreFields.has(k)), []);
});

test('reviews.plan_id is held by the review row, so its holder words read from the review', () => {
  assert.match(graphPy, /kind == 'review':\s*\n\s*_edge\(out, me, 'reviews\.plan_id'/);
  assert.equal(edgeWords('reviews.plan_id', true), 'reviews plan');
});

test('the two mission-holder pairs share their holder words and pin both exact pairs', () => {
  assert.deepEqual(EDGE_WORDS['plans.mission_id'], ['of mission', 'plan']);
  assert.deepEqual(EDGE_WORDS['executions.mission_id'], ['of mission', 'execution']);
});
