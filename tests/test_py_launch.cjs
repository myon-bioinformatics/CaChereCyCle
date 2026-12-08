// Real Node -> parent py_launch -> CCCC round trip. Run with Node's native test runner.
"use strict";

const assert = require("node:assert/strict");
const { test } = require("node:test");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { call } = require("../.parent/tools/py_launch.cjs");

test("put, entry and sync preserve verified bytes through the real Python launcher", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "ccr-"));
  try {
    const store = path.join(dir, "store.jsonl");
    const src = path.join(dir, "a.png");
    const cache = path.join(dir, "cache");
    const original = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
    fs.writeFileSync(src, original);
    const put = call("cacherecycle.py", "put", { args: [src, "demo.icon"], kwargs: { store } });
    const got = call("cacherecycle.py", "entry", { args: ["demo.icon"], kwargs: { store } });
    assert.equal(put.mime, "image/png");
    assert.deepEqual(Buffer.from(got.b64, "base64"), original);
    assert.equal(got.sha256, put.sha256);
    const request = { args: [["demo.icon"]], kwargs: { store, cache } };
    const synced = call("cacherecycle.py", "sync", request);
    assert.equal(synced.written.length, 1);
    assert.deepEqual(fs.readFileSync(synced.written[0]), original);
    const reused = call("cacherecycle.py", "sync", request);
    assert.deepEqual(reused.written, []);
    assert.deepEqual(reused.kept, synced.written);
    // A corrupt derived asset must be restored from the verified source, not accepted.
    fs.writeFileSync(synced.written[0], Buffer.from("corrupt"));
    const repaired = call("cacherecycle.py", "sync", request);
    assert.deepEqual(repaired.written, synced.written);
    assert.deepEqual(fs.readFileSync(repaired.written[0]), original);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
