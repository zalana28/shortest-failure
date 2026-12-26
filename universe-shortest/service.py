"""In-guest checkout and out-of-snapshot synthetic cashier. IPC is Unix-domain only."""

import json
import os
import secrets
import socket
import sqlite3
import sys
import time
from pathlib import Path


def uid():
    return secrets.token_hex(12)


class Client:
    def __init__(self):
        self.state = dict(
            marker=uid(),
            order=uid(),
            rival=uid(),
            seat=uid(),
            pid=os.getpid(),
            status="armed",
            attempt=1,
        )
        self.arm = time.monotonic_ns()
        self.acked = None

    def call(self, q):
        op = q["op"]
        if op == "status":
            return {**self.state, "armed": self.arm, "ack": self.acked}
        if op == "ack":
            if q["order"] != self.state["order"] or self.acked not in (
                q["debit"],
                None,
            ):
                raise ValueError("foreign response")
            self.acked = q["debit"]
            self.state["status"] = "done"
            return self.call({"op": "status"})
        if op not in ("initial", "retry", "rival", "unknown"):
            raise ValueError("invalid request")
        if op == "unknown":
            return {"result": "HOLD", "order": self.state["order"]}
        if op == "initial":
            if self.state["status"] != "armed":
                raise ValueError("already sent")
            self.state["status"] = "pending"
        if op == "retry":
            if self.state["status"] != "pending":
                return dict(skipped=self.state["status"])
            self.state["attempt"] += 1
        rival = op == "rival"
        order = self.state["rival" if rival else "order"]
        version = q.get("revision", "v1")
        if version not in ("v1", "v2"):
            raise ValueError(version)
        return dict(
            order=order,
            seat=self.state["seat"],
            buyer="B" if rival else "A",
            amount=1,
            attempt=self.state["attempt"] if not rival else 1,
            revision=version,
            key=(order if version == "v1" or q.get("stable", False) else "v2/" + order),
        )


class Cashier:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.executescript("""
        PRAGMA synchronous=FULL;
        CREATE TABLE IF NOT EXISTS identity(id TEXT);
        CREATE TABLE IF NOT EXISTS channels(world TEXT PRIMARY KEY,g INTEGER,client TEXT);
        CREATE TABLE IF NOT EXISTS journal(seq INTEGER PRIMARY KEY AUTOINCREMENT,world TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS debit(world TEXT,k TEXT,payload TEXT,ref TEXT UNIQUE,PRIMARY KEY(world,k));
        CREATE TABLE IF NOT EXISTS ticket(world TEXT,seat TEXT,owner TEXT,ref TEXT,PRIMARY KEY(world,seat));
        """)
        with self.db:
            self.db.execute(
                "INSERT INTO identity SELECT ? WHERE NOT EXISTS (SELECT 1 FROM identity)",
                (uid(),),
            )
        self.identity = dict(
            process=uid(),
            pid=os.getpid(),
            volume=self.db.execute("SELECT id FROM identity").fetchone()[0],
        )

    def read(self, world):
        return [
            dict(seq=i, **json.loads(row))
            for i, row in self.db.execute(
                "SELECT seq,body FROM journal WHERE world=? ORDER BY seq", (world,)
            )
        ]

    def call(self, q):
        with self.db:
            w = q["world"]
            op = q["op"]
            args = (w,)
            if op == "read":
                return dict(
                    identity=self.identity,
                    rows=self.read(w),
                    debits=[
                        dict(ref=x[0], key=x[1], payload=json.loads(x[2]))
                        for x in self.db.execute(
                            "SELECT ref,k,payload FROM debit WHERE world=? ORDER BY rowid",
                            args,
                        )
                    ],
                    tickets=[
                        dict(seat=x[0], owner=x[1], ref=x[2])
                        for x in self.db.execute(
                            "SELECT seat,owner,ref FROM ticket WHERE world=?", args
                        )
                    ],
                )
            g, client = q["generation"], q["client"]
            old = self.db.execute(
                "SELECT g,client FROM channels WHERE world=?", args
            ).fetchone()
            req = q.get("request")
            result = {"kind": "STALE"}
            if op == "bind":
                if g == (old[0] + 1 if old else 0) and (not old or old[1] != client):
                    self.db.execute(
                        "INSERT OR REPLACE INTO channels VALUES (?,?,?)", (w, g, client)
                    )
                    result = dict(kind="BOUND")
            elif old == (g, client):
                if op == "lookup":
                    result = dict(kind="UNKNOWN")
                elif op == "charge":
                    result = self.charge(w, req)
                else:
                    raise ValueError(op)
            row = dict(
                world=w, generation=g, client=client, op=op, request=req, result=result
            )
            i = self.db.execute(
                "INSERT INTO journal(world,body) VALUES (?,?)",
                (w, json.dumps(row, sort_keys=True)),
            ).lastrowid
            return dict(seq=i, **row)

    def charge(self, w, r):
        # Idempotency is deliberately scoped to a provider key, not the business order.
        payload = json.dumps(
            {k: r[k] for k in ("order", "seat", "buyer", "amount")}, sort_keys=True
        )
        found = self.db.execute(
            "SELECT payload,ref FROM debit WHERE world=? AND k=?", (w, r["key"])
        ).fetchone()
        if found:
            return (
                dict(kind="REPLAY", ref=found[1])
                if found[0] == payload
                else dict(kind="CONFLICT")
            )
        ticket = self.db.execute(
            "SELECT owner FROM ticket WHERE world=? AND seat=?", (w, r["seat"])
        ).fetchone()
        if ticket and ticket[0] != r["order"]:
            return dict(kind="SOLD")
        ref = uid()
        self.db.execute(
            "INSERT INTO debit VALUES (?,?,?,?)", (w, r["key"], payload, ref)
        )
        if not ticket:
            self.db.execute(
                "INSERT INTO ticket VALUES (?,?,?,?)", (w, r["seat"], r["order"], ref)
            )
        return dict(kind="DEBIT", ref=ref, issued=not ticket)


def exchange(path, q):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(12)
        s.connect(path)
        s.sendall(json.dumps(q).encode() + b"\n")
        return json.loads(s.makefile("rb").readline())


def serve(handler, path):
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(path)
        server.listen(8)
        cache = {}
        while True:
            conn, _ = server.accept()
            with conn:
                try:
                    q = json.loads(conn.makefile("rb").readline())
                    rpc = q.pop("rpc")
                    if rpc not in cache:
                        cache[rpc] = (q, json.dumps(handler.call(q)))
                    old, body = cache[rpc]
                    if old != q:
                        raise ValueError("RPC mismatch")
                    answer = json.loads(body)
                    conn.sendall(json.dumps(answer).encode() + b"\n")
                except (ConnectionError, ValueError, KeyError):
                    continue


if __name__ == "__main__":
    op = sys.argv[1]
    if op == "cashier":
        serve(Cashier("/ledger.sqlite"), "/cashier.sock")
    elif op == "client":
        serve(Client(), "/client.sock")
    elif op == "request":
        path = "/" + sys.argv[2] + ".sock"
        for _ in range(200):
            if Path(path).exists():
                break
            time.sleep(0.05)
        print(json.dumps(exchange(path, json.loads(sys.argv[3]))))
