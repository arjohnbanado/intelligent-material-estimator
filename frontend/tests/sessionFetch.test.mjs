import assert from "node:assert/strict";
import test from "node:test";
import { sessionFetch } from "../src/api/sessionFetch.ts";

const ok = () => new Response(null, { status: 204 });
const denied = () => new Response(null, { status: 401 });
globalThis.localStorage = { getItem: () => "test-account" };
globalThis.window = new EventTarget();

test("concurrent tabs and a delayed 401 share the renewed cookies", async () => {
  let queue = Promise.resolve();
  Object.defineProperty(navigator, "locks", { configurable: true, value: {
    request: (_, work) => (queue = queue.then(work)),
  } });
  const otherTab = await import("../src/api/sessionFetch.ts?tab=2");
  let valid = false;
  let refreshes = 0;
  let release;
  const delayed = new Promise(resolve => { release = resolve; });
  globalThis.fetch = async url => {
    if (url === "/api/auth/refresh") {
      refreshes++;
      valid = true;
      return ok();
    }
    if (url === "/late" && !valid) {
      await delayed;
      return denied();
    }
    return valid ? ok() : denied();
  };
  const late = sessionFetch("/late");
  const results = await Promise.all([sessionFetch("/a"), sessionFetch("/b"), otherTab.sessionFetch("/c")]);
  release();
  assert.ok((await late).ok);
  assert.ok(results.every(r => r.ok));
  assert.equal(refreshes, 1);
});

test("failed renewal never retries the protected request", async () => {
  const calls = [];
  globalThis.fetch = async url => { calls.push(url); return denied(); };
  assert.equal((await sessionFetch("/protected")).status, 401);
  assert.deepEqual(calls, ["/protected", "/api/auth/session", "/api/auth/refresh"]);
});
