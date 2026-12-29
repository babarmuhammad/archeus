// T-9066 #10 (fyq335): a rejected notification permission prompt must leave the
// checkbox off and the state denied, not an unhandled rejection. Source-shape
// probe: the Control surface has no DOM harness in clients/app.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const control = readFileSync(new URL('../src/surfaces/Control.tsx', import.meta.url), 'utf8');
const notifications = control.slice(control.indexOf('function Notifications()'), control.indexOf('// ── about'));

test('a rejected permission prompt sets the denied state and unticks the checkbox', () => {
  assert.match(notifications, /requestPermission\(\)\.then\([\s\S]*?\)\.catch\(\(\) => \{\s*setPermission\('denied'\);\s*setWanted\(false\);\s*\}\);/);
});
