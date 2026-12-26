"""Independent enumeration by combinations, with verdicts from recorded effects."""

from itertools import combinations
from collections import Counter
from rules import check, cut, inspect_ledger

STEPS = ("send", "lost", "probe", "upgrade", "rival", "retry")
ROLES = ("server", "worker")


def unique(xs, label):
    check(all(xs) and len(set(xs)) == len(xs), label)


def lineage(r):
    parent, pts, bank = r["original"], r["points"], r["bank"]
    trials = r["trials"]
    pairs = [parent] + [t["record"] for t in trials]
    for k in ROLES:
        check(
            pts[k]["of"] == parent[k]["vm"] and parent[k]["point"] is None,
            "Point source",
        )
        check(all(p[k]["point"] == pts[k]["id"] for p in pairs[1:]), "wrong Point")
    unique([pts[k]["id"] for k in ROLES], "Point reused")
    unique([p["server"]["net"] for p in pairs] + [bank["net"]], "shared network")
    check(all(p["server"]["net"] == p["worker"]["net"] for p in pairs), "split network")
    for field in ("disk", "vm"):
        unique(
            [p[k][field] for p in pairs for k in ROLES] + [bank[field]],
            "shared " + field,
        )
    unique([t["label"] for t in trials] + [r["label"]], "label")
    check(len(r["batches"]) == 22, "missing batch")
    base = [bank["vm"], *(parent[k]["vm"] for k in ROLES)]
    for i, b in enumerate(r["batches"]):
        group = trials[i * 3 : i * 3 + 3]
        stopped = [[t["record"][role]["vm"] for role in ROLES] for t in group]
        check(b["i"] == i * 3 and b["stopped"] == stopped, "retirement")
        check(
            sorted(b["active"]) == sorted(base + sum(stopped, []))
            and sorted(b["after"]) == sorted(base),
            "inventory",
        )


def kubernetes(r, t):
    check(t["nodes"] == r["initial"], "node identity")
    deploy = t["deploy"]
    rev = "v2" if "upgrade" in t["events"] else "v1"
    check(
        deploy["uid"] == r["stage"]["uid"] and deploy["desired"] == "v2",
        "deployment changed",
    )
    check(set(deploy["pods"]) == ({"v2"} if rev == "v2" else {"v1", "v2"}), "rollout")
    for version, pod in deploy["pods"].items():
        check(
            pod["ready"] == (version == rev)
            and pod["phase"] == "Running"
            and pod["node"] == "server"
            and pod["owner"] == deploy["rs"][version] == r["stage"]["rs"][version],
            "pod lineage",
        )
    check(
        t["http"]
        == dict(
            role="worker",
            trial=t["label"],
            nonce=rev,
            ip=deploy["pods"][rev]["ip"],
        ),
        "worker to Pod HTTP",
    )
    return rev


def trial(r, t):
    events = t["events"]
    mask = t["mask"]
    check(
        type(mask) is int
        and 0 <= mask < 64
        and events == [s for i, s in enumerate(STEPS) if mask & (1 << i)],
        "mask",
    )
    world = t["kind"] + "-" + str(mask)
    ch = dict(world=world, generation=0, client=t["record"]["worker"]["vm"])
    check(t["ch"] == ch and t["world"] == world, "binding")
    rev = kubernetes(r, t)
    state = r["before"]
    check(t["initial"] == state, "client continuity")
    ledger = t["ledger"]
    rows = ledger["rows"]
    check(
        t["empty"]
        == dict(
            identity=r["emptyBank"]["identity"], rows=rows[:1], tickets=[], debits=[]
        ),
        "dirty namespace",
    )
    cut(t["empty"], ledger)
    check(
        all(all(row[k] == v for k, v in ch.items()) for row in rows), "foreign writer"
    )
    sent = "send" in events
    pending = sent and "lost" in events
    retry = pending and "retry" in events

    def charge(other, attempt, version, key):
        return (
            "charge",
            dict(
                order=state["rival" if other else "order"],
                seat=state["seat"],
                buyer="B" if other else "A",
                amount=1,
                attempt=attempt,
                revision=version,
                key=key,
            ),
        )

    expected = [("bind", None)]
    if sent:
        expected.append(charge(False, 1, "v1", state["order"]))
    if "probe" in events:
        expected.append(("lookup", None))
    if "rival" in events:
        expected.append(charge(True, 1, "v1", state["rival"]))
    if retry:
        key = ("v2/" if rev == "v2" and t["kind"] != "repair" else "") + state["order"]
        expected.append(charge(False, 2, rev, key))
    check([(row["op"], row["request"]) for row in rows] == expected, "journal schedule")
    delivery = state.copy()
    if sent:
        delivery.update(
            status="pending" if pending else "done",
            ack=None if pending else rows[1]["result"]["ref"],
        )
    check(t["delivery"] == delivery, "ACK delivery")
    end = delivery.copy()
    if retry:
        end.update(status="done", ack=rows[-1]["result"]["ref"], attempt=2)
        check(t["retry"] == rows[-1]["request"], "retry payload")
    elif "retry" in events:
        check(t["retry"] == dict(skipped=delivery["status"]), "skipped retry")
    else:
        check("retry" not in t, "extra retry")
    check(t["end"] == end, "client completion")
    hits = inspect_ledger(ledger)
    actual = [
        d["ref"] for d in ledger["debits"] if d["payload"]["order"] == state["order"]
    ]
    check(bool(hits) == (len(set(actual)) > 1), "ledger verdict")
    return bool(hits)


def sqlite(r):
    journal = []
    debits = []
    tickets = []
    for t in sorted(r["trials"], key=lambda t: t["world"]):
        w = t["world"]
        l = t["ledger"]
        journal.extend(
            [row["seq"], {k: v for k, v in row.items() if k != "seq"}]
            for row in l["rows"]
        )
        debits.extend([w, d["key"], d["payload"], d["ref"]] for d in l["debits"])
        tickets.extend([w, x["seat"], x["owner"], x["ref"]] for x in l["tickets"])
    unique([x[-1] for x in debits], "provider ref reused")
    journal.sort(key=lambda x: x[0])
    check(
        [s for s, _ in journal] == list(range(1, len(journal) + 1)),
        "missing cashier events",
    )
    check(
        r["db"]
        == dict(
            integrity="ok",
            volume=r["emptyBank"]["identity"]["volume"],
            journal=journal,
            debits=debits,
            tickets=tickets,
        ),
        "SQLite readback",
    )


def audit(r):
    check(r["completed"] is True and r["remaining"] == [0] * 4, "incomplete run")
    check(r["events"][-1]["phase"] == "empty", "cleanup")
    check(tuple(r["alphabet"]) == STEPS, "domain")
    check(
        r["before"] == r["sourceAfter"]
        and r["before"]["status"] == "armed"
        and r["before"]["attempt"] == 1
        and r["before"]["ack"] is None,
        "source",
    )
    check(
        set(r["initial"]) == set(ROLES)
        and r["initial"] == r["sourceReady"]
        and all(n["ready"] for n in r["initial"].values()),
        "source readiness",
    )
    check(
        {k: v["ready"] for k, v in r["stage"]["pods"].items()}
        == {"v1": True, "v2": False},
        "gate state",
    )
    check(
        all(r["emptyBank"][k] == [] for k in ["debits", "tickets", "rows"]),
        "cashier baseline",
    )
    ts = r["trials"]
    check(
        Counter(t["kind"] for t in ts) == {"search": 64, "repeat": 1, "repair": 1},
        "missing trials",
    )
    check(
        r["reader"]["node"] == "worker"
        and r["reader"]["uid"]
        and r["reader"]["container"]
        and "wget" in r["reader"]["command"][-1],
        "worker reader",
    )
    lineage(r)
    search = {}
    controls = {}
    for t in ts:
        failed = trial(r, t)
        steps = tuple(t["events"])
        if t["kind"] == "search":
            check(steps not in search, "duplicate subsequence")
            search[steps] = failed
        else:
            controls[t["kind"]] = (
                steps,
                failed,
                t["ledger"]["rows"][-1]["result"]["kind"],
            )
    sqlite(r)
    domain = {item for k in range(7) for item in combinations(STEPS, k)}
    check(set(search) == domain, "incomplete search")
    failures = sorted((s for s in domain if search[s]), key=lambda x: (len(x), x))
    check(bool(failures), "no witness")
    n = len(failures[0])
    shortest = [s for s in failures if len(s) == n]
    check(
        controls["repeat"][0] in shortest and controls["repeat"][1:] == (True, "DEBIT"),
        "repeat",
    )
    check(controls["repair"] == (controls["repeat"][0], False, "REPLAY"), "repair")
    return dict(
        coverage=len(search),
        shorter=sum(len(s) < n for s in search),
        minimum=n,
        witnesses=shortest,
        failures=len(failures),
        restores=2 * len(ts),
        repeat="DOUBLE_DEBIT",
        repair="REPLAY",
    )
