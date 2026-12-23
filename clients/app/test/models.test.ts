// The Models part of Control > Resources: what a person reads for each offer,
// and how the two lists of GET /v1/models are grouped by tool.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { byTool, offerWords } from '../src/state/models.ts';

const offer = { harness_id: 'h', account_id: 'a1', account_label: 'Work', model_id: 'm', name: 'M', context_window: null, state: 'AVAILABLE', reason: null, until: null, served_at: null } as const;

test('a ready offer nothing has answered for says it is unproven', () => {
  assert.equal(offerWords(offer), 'Ready · unproven, no answer from it recorded yet');
});

test('a ready offer that only small calls still use says so', () => {
  assert.equal(offerWords({ ...offer, reason: 'Missions wait.' }), 'Ready · unproven, no answer from it recorded yet. Missions wait.');
});

test('a ready offer that answered says when', () => {
  assert.match(offerWords({ ...offer, served_at: '2026-01-01T00:00:00Z' }), /^Ready · last answered .+ ago$/);
});

test('every other state is words and its reason, never the code', () => {
  for (const state of ['NOT_CONFIGURED', 'DISABLED', 'HARNESS_UNSUPPORTED', 'AUTH_REQUIRED', 'HEALTH_CHECK_FAILED', 'UNAVAILABLE'] as const) {
    const said = offerWords({ ...offer, state, reason: 'Why it cannot.' });
    assert.ok(said.endsWith(': Why it cannot.'), said);
    assert.doesNotMatch(said, /[A-Z]_[A-Z]/);
  }
  assert.match(offerWords({ ...offer, state: 'UNAVAILABLE', reason: 'Limit.', until: '2026-01-01T10:00:00Z' }), /until 2026-01-01 10:00 UTC/);
});

test('offers and catalogue rows stay apart, under their own tool', () => {
  const row = { harness_id: 'h', id: 'm', name: 'M', family: null, provider: null, context_window: null, efforts: [], source: 'bundled', observed_at: null } as const;
  const [h, other] = byTool({ tools: [{ harness_id: 'h', name: 'H', installed: true, notes: [] }, { harness_id: 'o', name: 'O', installed: false, notes: [] }], catalogue: [{ ...row, efforts: [] }], offers: [offer] });
  assert.equal(h!.offers.length, 1);
  assert.equal(h!.catalogue.length, 1);
  assert.deepEqual([other!.offers, other!.catalogue], [[], []]);
});
