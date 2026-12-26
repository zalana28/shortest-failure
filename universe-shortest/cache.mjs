import { connect } from "virtax";
import assert from "node:assert/strict";
import { readFileSync, unlinkSync } from "node:fs";
import { image, lab } from "./common.mjs";
assert.equal(process.env.UNIVERSE_LAB, "isolated");
const cmd = process.argv[2];
if (cmd === "warm")
  await lab("warm-" + Date.now(), async ({ source }) => {
    await source();
  });
else {
  assert.equal(cmd, "close");
  const file = "../busy-cache.json",
    cached = JSON.parse(readFileSync(file));
  assert(cached.id.startsWith("ubcache-") && cached.image === image);
  const c = await connect();
  try {
    const d = await c.disk.get(cached.disk);
    assert.equal(d.labels.universe, cached.id);
    await c.disk.remove(d);
    unlinkSync(file);
  } finally {
    await c.close();
  }
}
