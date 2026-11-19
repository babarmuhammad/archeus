// pv20-fyq123: two tabs of one origin, each with its own credential. The first tab
// leads the stream (the Web Lock is shared by the origin); the second follows over the
// shared BroadcastChannel. A refusal of the leader's credential is a fact about that
// credential only, so the follower's session must not hear it.
import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { subscribe, UNAUTHENTICATED, type Frame } from '../src/api/stream.ts';

const g = globalThis as Record<string, unknown>;

type Tab = { onmessage: ((m: { data: Frame }) => void) | null; name: string; close(): void };

let savedNavigator: PropertyDescriptor | undefined;
let savedChannel: unknown;
let savedFetch: unknown;
let bus: Tab[];
let locked: boolean;

async function settle() {
  for (let i = 0; i < 50; i++) await new Promise<void>((r) => setImmediate(r));
}

function install() {
  bus = [];
  locked = false;
  savedNavigator = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  savedChannel = g.BroadcastChannel;
  savedFetch = g.fetch;
  Object.defineProperty(globalThis, 'navigator', {
    value: {
      locks: {
        request: (_name: string, _opts: unknown, cb: () => unknown) => {
          if (locked) return new Promise(() => undefined); // queued behind the leader
          locked = true;
          return Promise.resolve(cb());
        },
      },
    },
    configurable: true,
    writable: true,
  });
  g.BroadcastChannel = class implements Tab {
    onmessage: ((m: { data: Frame }) => void) | null = null;
    name: string;
    constructor(name: string) {
      this.name = name;
      bus.push(this);
    }
    postMessage(data: Frame) {
      for (const t of bus) if (t !== this && t.name === this.name) t.onmessage?.({ data });
    }
    close() {
      bus.splice(bus.indexOf(this), 1);
    }
  };
  g.fetch = async (_path: string, init: RequestInit) => {
    const auth = (init.headers as Record<string, string>).Authorization;
    if (auth === 'Bearer token-a') return new Response(null, { status: 401 });
    return new Promise<Response>(() => undefined); // the follower's own stream is not the point here
  };
}

afterEach(() => {
  if (savedNavigator) Object.defineProperty(globalThis, 'navigator', savedNavigator);
  else delete g.navigator;
  g.BroadcastChannel = savedChannel;
  g.fetch = savedFetch;
});

test("a leader's refused credential is not announced to a tab signed in with another valid credential", { todo: 'stream.ts:126 the leader posts UNAUTHENTICATED on the shared archeus-events channel and the follower relays it (else onFrame, :115); App.tsx:198 then signs the follower out although its own token is valid' }, async () => {
  install();
  const heardByB: Frame[] = [];
  const stopA = subscribe('token-a', () => undefined);
  const stopB = subscribe('token-b', (f) => heardByB.push(f));
  await settle();
  assert.equal(heardByB.some((f) => f.event === UNAUTHENTICATED), false);
  stopA();
  stopB();
});
