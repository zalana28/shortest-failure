"""Offline checker. Never imports the actor or the experiment controller."""

import json, sys
from pathlib import Path
from datetime import datetime
from rules import check
from stamps import digest, validate, BASE, sources


def signed(folder):
    intent = folder / "intent.json"
    result = folder / "result.json"
    times = [validate(p) for p in (intent, result)]
    t0, t1 = [datetime.strptime(s, "%b %d %H:%M:%S %Y GMT") for s in times]
    check(t0 < t1, "timestamp order")
    check(
        json.loads(result.read_text())
        == {
            k: digest(folder / k)
            for k in ["intent.json", "intent.json.tsr", "receipt.json"]
        },
        "receipt commitment",
    )
    d = json.loads(intent.read_text())
    r = json.loads((folder / "receipt.json").read_text())
    check(
        r["anchor"] == digest(folder / "intent.json.tsr") and d["tag"] == r["tag"],
        "start binding",
    )
    for k, h in d["files"].items():
        f = (BASE / k).resolve()
        check(
            f.is_relative_to(BASE) and f.is_file() and digest(f) == h,
            "source integrity " + k,
        )
    check(all(d["files"][k] == h for k, h in r["code"].items()), "executed code")
    return r, times


def verify(path):
    from audit.coverage import audit

    r, times = signed(path)
    check(
        json.loads((path / "intent.json").read_text())["files"] == sources(),
        "incomplete source manifest",
    )
    print(r["tag"], times, json.dumps(audit(r)))


if __name__ == "__main__":
    if not sys.argv[1:]:
        raise SystemExit("Supply a receipt directory")
    for arg in sys.argv[1:]:
        verify(Path(arg))
