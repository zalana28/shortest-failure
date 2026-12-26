"""Query actual SQLite tables through a separate read-only connection."""

import json
import sqlite3

db = sqlite3.connect("file:/ledger.sqlite?mode=ro", uri=True)
db.execute("BEGIN")
print(
    json.dumps(
        {
            "integrity": db.execute("pragma integrity_check").fetchone()[0],
            "volume": db.execute("select id from identity").fetchone()[0],
            "journal": [
                [seq, json.loads(body)]
                for seq, body in db.execute("select seq,body from journal order by seq")
            ],
            "debits": [
                [w, key, json.loads(payload), ref]
                for w, key, payload, ref in db.execute(
                    "select world,k,payload,ref from debit order by world,rowid"
                )
            ],
            "tickets": db.execute(
                "select world,seat,owner,ref from ticket order by world,seat"
            ).fetchall(),
        }
    )
)
