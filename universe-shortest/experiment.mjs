import { control } from "./control.mjs";
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { setTimeout as wait } from "node:timers/promises";

const alphabet = ["send", "lost", "probe", "upgrade", "rival", "retry"];
const shortest = 1 + 2 + 8 + 32;
const schedule = Array.from({ length: 64 }, (_, i) => ({
  mask: (i * 17 + 63) % 64,
  kind: "search",
}));
schedule.push(
  { mask: shortest, kind: "repeat" },
  { mask: shortest, kind: "repair" },
);

export async function experiment({
  h,
  data,
  log,
  root,
  together,
  inspect,
  pair,
  pts,
  ready,
  c,
  roles,
}) {
  const ctrl = control(h);
  data.alphabet = alphabet;
  data.stage = await inspect(root.v.server, "rollout", "stage");
  data.reader = await inspect(root.v.server, "install");
  await ctrl.start();
  data.before = await ctrl.client(root);
  await ctrl.capture(root, pts);
  data.trials = [];
  data.batches = [];
  async function trial(p, spec) {
    const { mask, kind } = spec;
    const events = alphabet.filter((_, i) => mask & (1 << i));
    const world = kind + "-" + mask;
    const t = { mask, kind, world, events, record: p.record, label: p.label };
    t.initial = await ctrl.client(p);
    assert.deepEqual(t.initial, data.before);
    t.nodes = await ready(p);
    t.ch = await ctrl.bind(world, p);
    t.empty = await ctrl.read(world);
    const acknowledge = (debit) =>
      ctrl.client(p, "ack", { order: t.initial.order, debit });
    if (events.includes("send")) {
      const reply = await ctrl.send(world, p, await ctrl.client(p, "initial"));
      if (!events.includes("lost")) await acknowledge(reply.result.ref);
    }
    t.delivery = await ctrl.client(p);
    if (events.includes("probe")) await ctrl.post(t.ch, "lookup");
    // No upgrade leaves the staged Pod gated, with v1 the only Ready endpoint.
    t.deploy = await inspect(
      p.v.server,
      "rollout",
      events.includes("upgrade") ? "continue" : "mixed",
    );
    const serving = Object.values(t.deploy.pods).filter((x) => x.ready);
    assert.equal(serving.length, 1);
    t.http = await inspect(p.v.worker, "fetch", serving[0].ip, p.label);
    assert.equal(t.http.nonce, events.includes("upgrade") ? "v2" : "v1");
    if (events.includes("rival"))
      await ctrl.send(world, p, await ctrl.client(p, "rival"));
    if (events.includes("retry")) {
      t.retry = await ctrl.client(p, "retry", {
        revision: t.http.nonce,
        stable: kind === "repair",
      });
      if (!t.retry.skipped) {
        const reply = await ctrl.send(world, p, t.retry);
        await acknowledge(reply.result.ref);
      }
    }
    t.end = await ctrl.client(p);
    t.ledger = await ctrl.read(world);
    log("observed", {
      world,
      debits: t.ledger.debits.length,
      tickets: t.ledger.tickets.length,
    });
    return t;
  }
  async function remove(resource, obj) {
    for (let i = 0; ; i++) {
      try {
        await resource.remove(obj);
        return;
      } catch (e) {
        if (i >= 4) throw e;
        await wait(500);
      }
    }
  }
  async function release(p) {
    const stopped = await ctrl.retire(p);
    await together(roles, async (role) => {
      const d = await c.disk.get(p.record[role].disk);
      assert.equal(d.labels.universe, data.id);
      await remove(c.machine, p.v[role]);
      await remove(c.disk, d);
    });
    assert.equal(p.network.labels.universe, data.id);
    await remove(c.network, p.network);
    return stopped;
  }
  for (let i = 0; i < schedule.length; i += 3) {
    const specs = schedule.slice(i, i + 3);
    const group = await together(specs, async ({ kind, mask }) =>
      pair("trial-" + kind + "-" + mask, true),
    );
    const active = await ctrl.active([root, ...group]);
    log("batch", { i, count: active.length });
    const rows = await together(group, (p, j) => trial(p, specs[j]));
    data.trials.push(...rows);
    const stopped = await together(group, release);
    const after = await ctrl.active([root]);
    data.batches.push({ i, active, stopped, after });
    writeFileSync(data.tag + ".progress", JSON.stringify(data));
    log("covered", { count: data.trials.length });
  }
  data.sourceAfter = await ctrl.client(root);
  data.sourceReady = await ready(root);
  data.db = await ctrl.database();
  log("sqlite_checked");
}
