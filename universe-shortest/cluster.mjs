import { lab, hash } from "./common.mjs";
import { readFileSync, existsSync } from "node:fs";
import { randomUUID, randomBytes } from "node:crypto";
import { setTimeout as sleep } from "node:timers/promises";
import assert from "node:assert/strict";
const tag = process.argv[2];
assert(/^seven-[a-z0-9-]+$/.test(tag) && !existsSync(tag + ".json"));
const roles = ["server", "worker"],
  seed = () => randomBytes(16).toString("hex");
const program = [
  "cluster.mjs",
  "control.mjs",
  "snapshot.py",
  "experiment.mjs",
  "common.mjs",
  "bridge.py",
  "start.sh",
  "service.py",
  "observe.py",
  "package-lock.json",
];
await lab(tag, async (h) => {
  const {
    c,
    make,
    net,
    exec,
    upload,
    source,
    getip,
    together,
    log,
    data,
    snap,
    stop,
    labels,
  } = h;
  data.code = Object.fromEntries(
    program.map((f) => [f, hash(readFileSync(f))]),
  );
  const join = seed() + seed(),
    pts = {};
  const shell = (m, cmd) => exec(m, ["/bin/sh", "-ec", cmd]);
  const put = (m, f, x) => c.machine.fs.write(m, "/" + f, x, { mode: 0o600 });
  const inspect = async (m, ...args) =>
    JSON.parse(await exec(m, ["python3", "-B", "/observe.py", ...args]));
  const report = async (m) =>
    shell(
      m,
      `cat /role; echo; tail -4 /tmp/boot /tmp/bridge 2>/dev/null || true;cat /netstat.json 2>/dev/null || true; grep -Ei 'error|failed|fatal|refused|unknown flag|invalid|not found' /tmp/kube.log 2>/dev/null|grep -viE 'token|secret|password|credential|certificate|key|bearer' |tail -4 |cut -c1-200`,
    );
  async function pair(name, clone) {
    const network = await net(name),
      v = {},
      record = {},
      label = seed();
    await together(roles, async (role) => {
      const { m, record: rec } = await make(
        name + "-" + role,
        network,
        "while [ ! -s /start.sh ];do sleep .1;done; /bin/sh /start.sh; sleep 650",
        clone ? pts[role] : null,
        role === "server" ? 3 : 2,
      );
      v[role] = m;
      record[role] = rec;
      if (clone) return;
      rec.tools = await upload(m, "../tools.tgz", "/tmp/tools.tgz");
      await shell(
        m,
        "tar xzf /tmp/tools.tgz -C /;mkdir -p /var/lib/rancher/k3s/agent/images /sys/fs/cgroup /run /etc/rancher/k3s",
      );
      rec.apps = await upload(
        m,
        "../kube/apps.tar.gz",
        "/var/lib/rancher/k3s/agent/images/apps.tar.gz",
      );
      rec.k3s = await upload(m, "../kube/k3s", "/usr/local/bin/k3s");
      assert.equal(
        rec.k3s,
        "267d18da7b3c837d82283f0588fb9031a8a6ff3c0dac772c260c40852ce515f6",
      );
      await shell(m, "chmod 755 /usr/local/bin/k3s");
      for (const f of ["start.sh", "service.py", "bridge.py", "observe.py"])
        await put(m, f, readFileSync(f));
      for (const [f, x] of Object.entries({ role, join })) await put(m, f, x);
    });
    await together(roles, async (r, i) => {
      await put(
        v[r],
        "incoming",
        JSON.stringify({
          ip: getip(v[r]),
          peer: getip(v[roles[1 - i]]),
          label,
        }),
      );
      await shell(v[r], "mv /incoming /link; touch /staged");
    });
    log(name + "_linked");
    return { v, record, label, network };
  }
  await source();
  data.anchor = process.argv[3];
  assert(/^[0-9a-f]{64}$/.test(data.anchor));
  const root = await pair("primary", false);
  data.original = root.record;
  data.label = root.label;
  async function ready(p) {
    try {
      return await inspect(p.v.server, "ready");
    } catch (e) {
      for (const r of roles)
        console.error((await report(p.v[r])).replaceAll(join, "[redacted]"));
      throw e;
    }
  }
  data.initial = await ready(root);
  log("nodes_ready");
  const { experiment } = await import("./experiment.mjs");
  await experiment({
    h,
    data,
    log,
    c,
    root,
    together,
    shell,
    inspect,
    pair,
    pts,
    roles,
    ready,
    labels,
    snap,
    stop,
  });
});
