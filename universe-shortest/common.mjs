import assert from "node:assert/strict";
import { connect, GiB } from "virtax";
import { setTimeout as sleep } from "node:timers/promises";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { createHash, randomUUID } from "node:crypto";
export const hash = (b) => createHash("sha256").update(b).digest("hex");
export const image =
  "docker.io/library/postgres@sha256:13549a9e842d6c688c77087e518976f54fa998fb961eeb642e9f86ff0af27caa";
export async function lab(tag, body) {
  assert.equal(process.env.UNIVERSE_LAB, "isolated");
  assert.equal(process.env.UNIVERSE_IMAGE, image);
  const c = await connect(),
    id = "ub-" + randomUUID(),
    labels = { universe: id },
    signal = AbortSignal.timeout(2940000);
  const start = performance.now(),
    events = [];
  function log(phase, more = {}) {
    const event = { phase, ms: Math.floor(performance.now() - start), ...more };
    console.log(JSON.stringify(event));
    events.push(event);
  }
  const data = { tag, id, image, events };
  log("started", { id });
  const getip = (m) => m.devices.find((d) => d.kind === "net").ip;
  async function together(list, fn) {
    const res = await Promise.allSettled(list.map(fn));
    const err = res.find((r) => r.status === "rejected");
    if (err) throw err.reason;
    return res.map((r) => r.value);
  }
  async function exec(m, cmd) {
    const safe =
      cmd.includes("request") ||
      (cmd.includes("/observe.py") &&
        ["ready", "fetch", "continue", "mixed"].includes(cmd.at(-1))) ||
      cmd.includes("fetch") ||
      (cmd.includes("-c") && cmd.includes("python3"));
    let r;
    for (let i = 0; ; i++) {
      try {
        r = await c.machine.exec(m, cmd, { user: "root", signal });
        break;
      } catch (e) {
        if (
          !safe ||
          i >= 3 ||
          !String(e).includes("connection to a control node broke")
        )
          throw e;
        log("transport_retry", { vm: m.id });
        await sleep(1000);
      }
    }
    const out = Buffer.from(r.output).toString();
    if (r.code !== 0)
      throw new Error(
        [
          m.name,
          r.code,
          out.slice(-1150),
          Buffer.from(r.errors).toString().slice(-950),
        ].join(" "),
      );
    return out.trim();
  }
  async function stop(vm) {
    const m = await c.machine.get(vm);
    if (!["stopped", "hibernated"].includes(m.phase)) {
      await c.machine.stop(vm, { force: true });
      await c.machine.until(vm, "stopped", {
        signal: AbortSignal.timeout(25000),
      });
    }
  }
  async function clean() {
    const objects = [c.machine, c.point, c.disk, c.network];
    for (let i = 0; i < 5; i++) {
      try {
        for (const resource of objects) {
          const items = await resource.list({ labels });
          for (const item of items.reverse()) {
            assert.equal(item.labels.universe, id);
            if (resource === c.machine) await stop(item);
            await resource.remove(item);
          }
        }
        const counts = await Promise.all(
          objects.map(async (t) => (await t.list({ labels })).length),
        );
        assert(counts.every((n) => n === 0));
        return counts;
      } catch (e) {
        if (i === 4) throw e;
        await sleep(800);
      }
    }
  }
  async function upload(m, file, path) {
    const b = readFileSync(file),
      prefix = "/tmp/chunk-" + randomUUID() + "-";
    for (let offset = 0, i = 0; offset < b.length; offset += 2 ** 20, i++)
      await c.machine.fs.write(
        m,
        prefix + String(i).padStart(4, "0"),
        b.subarray(offset, offset + 2 ** 20),
        { mode: 0o600 },
      );
    assert(/^\/[a-zA-Z0-9_./-]+$/.test(path));
    await exec(m, [
      "sh",
      "-ec",
      "cat " +
        prefix +
        "* > " +
        path +
        ";echo '" +
        hash(b) +
        "  " +
        path +
        "'|sha256sum -c -;rm " +
        prefix +
        "*",
    ]);
    return hash(b);
  }
  let base;
  async function source() {
    if (base) return base;
    const file = "../busy-cache.json";
    const cache = existsSync(file) ? JSON.parse(readFileSync(file)) : null;
    if (cache) {
      assert(cache.id.startsWith("ubcache-") && cache.image === image);
      const d = await c.disk.get(cache.disk);
      assert.equal(d.labels.universe, cache.id);
      base = await c.image.oci(d, { signal });
    } else {
      const label = "ubcache-" + randomUUID();
      const cached = await c.image.oci(image, {
        labels: { universe: label },
        name: label,
        signal,
      });
      writeFileSync(
        file,
        JSON.stringify({ id: label, disk: cached.disk, image }),
        { flag: "wx", mode: 0o600 },
      );
      base = cached;
    }
    log("image");
    return base;
  }
  async function make(name, net, command, point = null, gib = 1) {
    const opt = { name: id + "-" + name, labels };
    const b = point ? null : await source();
    const disk = await c.disk.copy(point ? point.disks.boot : b.disk, opt);
    await c.waitForReady(disk, { signal });
    const devices = [
      c.machine.device.net({ name: "main", network: net, egress: false }),
    ];
    const vm = await c.machine.create(
      point
        ? {
            ...opt,
            devices,
            from: await c.image.point(point, { disk, signal }),
          }
        : {
            ...opt,
            devices,
            from: { ...b, disk: disk.id },
            cpus: gib > 1 ? 2 : 1,
            memory: GiB(gib),
            user: "root",
            workdir: "/",
            command: ["/bin/sh"],
            args: ["-c", command],
          },
    );
    await c.machine.until(vm, "running", { signal });
    const m = await c.machine.get(vm);
    return {
      m,
      record: {
        vm: m.id,
        net: net.id,
        disk: disk.id,
        ip: getip(m),
        point: point?.id ?? null,
      },
    };
  }
  async function snap(vm, role) {
    const pt = await c.waitForReady(
      await c.machine.capture(vm, { name: id + "-point-" + role, labels }),
      { signal },
    );
    assert(pt.ready && !pt.failed && !pt.doubtful && pt.of === vm.id);
    return pt;
  }
  async function net(name) {
    return c.network.create({ name: id + "-" + name, labels });
  }
  try {
    await body({
      c,
      labels,
      signal,
      data,
      log,
      make,
      source,
      upload,
      exec,
      together,
      getip,
      snap,
      stop,
      net,
    });
    data.completed = true;
  } catch (e) {
    data.completed = false;
    console.error(String(e.stack).slice(0, 2000));
    process.exitCode = 1;
  } finally {
    try {
      data.remaining = await clean();
      log("empty");
    } finally {
      writeFileSync(tag + ".json", JSON.stringify(data, null, 2) + "\n", {
        flag: "wx",
      });
      await c.close();
    }
  }
}
