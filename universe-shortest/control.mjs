import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
export const seed = () => randomBytes(16).toString("hex");
export function control({
  c,
  data,
  exec,
  make,
  net,
  upload,
  labels,
  log,
  stop,
  together,
  snap,
}) {
  const view = async (m, svc, q) =>
    JSON.parse(
      await exec(m, [
        "python3",
        "-B",
        "/service.py",
        "request",
        svc,
        JSON.stringify({ ...q, rpc: seed() }),
      ]),
    );
  let bank;
  const registry = new Map();
  const open = async (name, role, network, point = null) => {
    const pair = await make(
      name,
      network,
      "while [ ! -f /prepared ];do sleep .05;done;python3 -Bu /service.py " +
        role +
        " >/tmp/actor 2>&1;sleep 660",
      point,
    );
    if (!point) {
      pair.record.tools = await upload(
        pair.m,
        "../tools.tgz",
        "/tmp/tools.tgz",
      );
      await exec(pair.m, [
        "sh",
        "-ec",
        'tar xzf /tmp/tools.tgz -C /;python3 -c "import sqlite3"',
      ]);
      await c.machine.fs.write(
        pair.m,
        "/service.py",
        readFileSync("service.py"),
        { mode: 0o600 },
      );
      await exec(pair.m, ["touch", "/prepared"]);
    }
    return pair;
  };
  const start = async () => {
    bank = await open("cashier", "cashier", await net("vault"));
    data.bank = bank.record;
    data.emptyBank = await read("source");
    log("cashier_online");
  };
  const read = (world) => view(bank.m, "cashier", { world, op: "read" });
  const client = (p, op = "status", args = {}) =>
    view(p.v.worker, "client", { op, ...args });
  const post = (channel, op, request = null) =>
    view(bank.m, "cashier", { ...channel, op, request });
  const bind = async (world, p, generation = 0) => {
    const channel = { world, generation, client: p.record.worker.vm };
    assert.equal((await post(channel, "bind")).result.kind, "BOUND");
    registry.set(world, channel);
    return channel;
  };
  const send = async (world, p, req) => {
    const ch = registry.get(world);
    assert.equal(ch.client, p.v.worker.id);
    return post(ch, "charge", req);
  };
  const active = async (list) => {
    const actual = (await c.machine.list({ labels }))
      .filter((x) => x.phase === "running")
      .map((x) => x.id)
      .sort();
    const expected = [
      bank.m.id,
      ...list.flatMap((p) => ["server", "worker"].map((k) => p.v[k].id)),
    ].sort();
    assert.deepEqual(actual, expected);
    return actual;
  };
  const retire = async (p) => {
    const stopped = await together(["server", "worker"], async (role) => {
      const m = await c.machine.get(p.v[role]);
      assert.equal(m.labels.universe, data.id);
      assert.equal(m.id, p.record[role].vm);
      assert(m.name.startsWith(data.id + "-trial-"));
      assert(
        ![
          data.original?.worker.vm,
          data.original?.server.vm,
          bank.m.id,
        ].includes(m.id),
      );
      await stop(m);
      const after = await c.machine.get(m);
      assert.equal(after.phase, "stopped");
      return after.id;
    });
    log("pair_stopped", { stopped });
    return stopped;
  };
  const capture = async (p, pts) => {
    data.points = {};
    await together(["server", "worker"], async (r) => {
      log("capture_" + r);
      const pt = await snap(p.v[r], r);
      pts[r] = pt;
      const m = await c.machine.get(p.v[r]);
      data.points[r] = { id: pt.id, of: pt.of, phase: m.phase };
      log("captured_" + r);
      if (m.phase === "hibernated") await c.machine.wake(m, { wait: true });
    });
  };
  return {
    database: async () =>
      JSON.parse(
        await exec(bank.m, [
          "python3",
          "-B",
          "-c",
          readFileSync("snapshot.py", "utf8"),
        ]),
      ),
    start,
    client,
    post,
    bind,
    send,
    read,
    active,
    retire,
    capture,
    open,
  };
}
