"""RFC 3161 timestamp receipts. Only a hash imprint and timestamp nonce leave the operator."""

import hashlib
import json
import os
import ssl
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent
URL = "http://timestamp.digicert.com"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def digest(p):
    return sha(p.read_bytes())


def run(*cmd):
    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=25, check=True
    ).stdout.strip()


def validate(path):
    roots = (
        os.environ.get("UNIVERSE_CA")
        or ssl.get_default_verify_paths().cafile
        or "/etc/ssl/cert.pem"
    )
    result = run(
        "openssl",
        "ts",
        "-verify",
        "-sha256",
        "-data",
        str(path),
        "-in",
        str(path) + ".tsr",
        "-CAfile",
        roots,
    )
    if result != "Verification: OK":
        raise ValueError("timestamp failed")
    if (
        run(
            "openssl",
            "ts",
            "-verify",
            "-queryfile",
            str(path) + ".tsq",
            "-in",
            str(path) + ".tsr",
            "-CAfile",
            roots,
        )
        != "Verification: OK"
    ):
        raise ValueError("query mismatch")
    lines = run("openssl", "ts", "-reply", "-in", str(path) + ".tsr", "-text")
    return next(
        row.split("Time stamp: ", 1)[1]
        for row in lines.splitlines()
        if "Time stamp: " in row
    )


def stamp(path):
    name = str(path)
    if Path(name + ".tsr").exists():
        raise FileExistsError(name + ".tsr")
    run(
        "openssl",
        "ts",
        "-query",
        "-data",
        name,
        "-sha256",
        "-cert",
        "-out",
        name + ".tsq",
    )
    run(
        "curl",
        "--fail",
        "--silent",
        "--show-error",
        "--max-time",
        "18",
        "-H",
        "Content-Type: application/timestamp-query",
        "-H",
        "Accept: application/timestamp-reply",
        "--data-binary",
        "@" + name + ".tsq",
        URL,
        "-o",
        name + ".tsr",
    )
    print("Verified timestamp", validate(path), flush=True)


def manifest(files):
    return {str(f.relative_to(BASE)): digest(f) for f in sorted(files)}


def sources():
    return manifest(
        [
            x
            for x in BASE.iterdir()
            if x.is_file()
            and (
                x.suffix in (".mjs", ".sh", ".json")
                or x.suffix == ".py"
                or x.name == "universe"
            )
        ]
        + [x for x in (BASE / "lab").iterdir() if x.is_file()]
        + list((BASE / "audit").glob("*.py"))
    )


def save(p, d):
    with p.open("x") as f:
        json.dump(d, f, sort_keys=True, indent=2)


def commit(folder, tag):
    folder.mkdir(exist_ok=False, parents=True)
    p = folder / "intent.json"
    files = sources()
    save(p, dict(tag=tag, nonce=os.urandom(32).hex(), files=files))
    stamp(p)
    return digest(folder / "intent.json.tsr")


def seal(folder):
    p = folder / "result.json"
    save(
        p,
        {
            s: digest(folder / s)
            for s in ["intent.json", "intent.json.tsr", "receipt.json"]
        },
    )
    stamp(p)
