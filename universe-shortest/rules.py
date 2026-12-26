"""Cross-check raw provider effects. Never import the checkout actor."""


def check(x, why):
    if not x:
        raise ValueError(why)


def inspect_ledger(view):
    rows = view["rows"]
    meta = {}
    seen = {}
    owners = {}
    applied = []
    gen = -1
    client = None
    witness = []
    last = 0
    for row in rows:
        seq = row["seq"]
        check(seq > last, "nonmonotonic cashier sequence")
        last = seq
        result = row["result"]
        k = result["kind"]
        e = row["generation"]
        vm = row["client"]
        if row["op"] == "bind":
            check(e == gen + 1 and vm != client and k == "BOUND", "invalid generation")
            gen = e
            client = vm
            continue
        if (e, vm) != (gen, client):
            check(k == "STALE", "expired writer")
            continue
        if row["op"] == "lookup":
            check(k == "UNKNOWN", "not authoritative")
            continue
        check(row["op"] == "charge", "unknown operation")
        r = row["request"]
        key = r["key"]
        order = r["order"]
        seat = r["seat"]
        payload = {x: r[x] for x in ("order", "seat", "buyer", "amount")}
        if key in meta:
            body, ref = meta[key]
            if body != payload:
                check(k == "CONFLICT", "payload mismatch")
            else:
                check(k == "REPLAY" and result["ref"] == ref, "incorrect replay")
        elif seat in owners and owners[seat]["owner"] != order:
            check(k == "SOLD", "seat reassigned")
        else:
            check(k == "DEBIT", "missing debit")
            ref = result["ref"]
            check(ref and ref not in [a["ref"] for a in applied], "reused debit id")
            check(result["issued"] == (seat not in owners), "ticket overwrite")
            owners.setdefault(seat, dict(seat=seat, owner=order, ref=ref))
            applied.append(dict(ref=ref, key=key, payload=payload))
            meta[key] = (payload, ref)
            if order in seen:
                witness.append([seen[order], seq])
            else:
                seen[order] = seq
    check(applied == view["debits"], "unmatched debit table")
    check(list(owners.values()) == view["tickets"], "unmatched tickets")
    return witness


def cut(before, after):
    check(before["identity"] == after["identity"], "cashier replaced")
    check(
        before["rows"] == after["rows"][: len(before["rows"])], "missing causal prefix"
    )
    for name in ("debits", "tickets"):
        check(before[name] == after[name][: len(before[name])], "lost committed effect")
    inspect_ledger(after)
