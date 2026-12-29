// Q215 (fyq235): server state that names an inherited property must not leak an
// Object member as text or throw. Probes go through the public functions only.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { endReason, present } from '../src/state/present.ts';

const NAMES = ['constructor', '__proto__', 'toString'];

for (const name of NAMES) {
  test(`present() treats an inherited state name ${name} as unknown, not a class`, () => {
    const look = present('mission', name);
    assert.equal(look.cls, 'neutral');
    assert.equal(look.label, name);
  });

  test(`endReason() reads an inherited stop_reason ${name} as the default stop`, () => {
    assert.equal(endReason({ state: 'ENDED_ERROR', exit_reason: 'killed', stop_reason: name }), 'stopped');
  });

  test(`endReason() reads an inherited failure ${name} as the default failure`, () => {
    assert.equal(
      endReason({ state: 'ENDED_ERROR', exit_reason: 'failed', failure: name }),
      'it ended with an error: the process exited with an error',
    );
  });
}
