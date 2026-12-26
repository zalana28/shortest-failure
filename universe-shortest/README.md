# UNIVERSE · Shortest Failure

**Which steps can disappear while a single checkout still creates two debits?**

This edition of The Seventh Machine runs a deletion search against a live K3s deployment. Each sequence gets a new server VM and worker VM restored from the same pair of Virtax Points. An external cashier keeps its SQLite database across the experiment. Every sequence starts with an empty namespace.

[Results](REPORT.md) · [Inventory sample](records/inventory.txt) · [Controller](experiment.mjs) · [Independent enumeration](audit/coverage.py) · [Host checks](records/boxd-verification.txt)

## Check the evidence offline

Run from this folder with Python 3.10+, OpenSSL with timestamp support, and a local CA bundle. Set UNIVERSE_CA if necessary. Verification does not contact Boxd.

```sh
shasum -a 256 -c SHA256SUMS
./universe prove
python3 -B -m unittest discover -s tests -v
```

The controller encodes each schedule in six bits. The verifier separately uses combinations of lengths zero through six. It checks the inventory of each batch, VM and disk lineage, the pre-send client marker, Kubernetes node identities, the worker Pod's HTTP target and output, client state transitions, the ledger and a read-only SQLite export. Missing schedules, suppressed retries presented as charges, shared trial disks or incomplete cleanup invalidate the result.

## What counts as a step?

The cost is the number of retained events in a subsequence of this fixed trace. Each event may occur at most once. Setup, state observations, the automatic receipt of an available reply and teardown are outside this count.

| Bit value | Event | Effect |
|---:|---|---|
| 1 | send | The armed client submits one v1 payment. |
| 2 | lost | The host withholds the reply to send. Without send there is no reply to lose. |
| 4 | probe | The client channel queries the cashier. This lookup never authorizes a charge. |
| 8 | upgrade | Release the staged v2 Pod. If absent, v1 remains the only Ready endpoint. |
| 16 | rival | A different order requests the same seat. |
| 32 | retry | The guest retries only when pending. An armed or completed client records a skip. |

After the gate decision, a restored worker Pod reads the version over HTTP from the server Pod. The reader starts before capture. A new trial label and target address reach it through a dedicated guest directory after restore. The verifier matches this label to the response file. The synthetic checkout process runs on the worker VM outside Kubernetes. It changes the provider key for v2 in the fault case. The repair keeps the initial business order key. The host transports synthetic requests and responses through Virtax guest exec.

The failure predicate counts distinct committed debit references for the original business order. It is independent of ticket count. The control trials repeat the previously hypothesized four-step witness and enable the stable-key repair. The verifier requires the repeat to be among the actual minima.

## Limits

This tests a fixed synthetic fault in an isolated lab. The experiment starts before the first charge for each trace. It withholds a response at the mailbox, without a second mid-trace VM crash. The previous edition tested mid-flight rewinds. Schedules with an inapplicable event still run on their own restored pair. The experiment does not cover permutations, repeated events, timing distributions, arbitrary workloads or host loss. A single execution per search mask cannot rule out intermittent failures. The three simultaneous pairs share one host and one cashier with distinct namespaces.

Operator-generated evidence is subject to operator trust. The separate SQLite reader bypasses the cashier API but uses the same VM. RFC 3161 binds controller source hashes and receipt digests to timestamps. The initial manifest includes the enumeration in audit/. The ZIP manifest adds tests, reports and the supplementary inventory. No provider attestation is implied.

## Optional fresh Boxd run

This uses a billable disposable host, an authenticated Boxd CLI on macOS, nested KVM, Bash, curl, Python and OpenSSL. The operator needs sufficient time for all 22 batches. The live command submits hash imprints to DigiCert. Prepare fetches pinned artifacts. Keep this lab private. Its inner transport is unencrypted.

```sh
set -eu
umask 077
export U_TMP="$(mktemp -d)"
export U_NAME="xorath-universe-$(python3 -c 'import secrets;print(secrets.token_hex(5))')"
boxd machine new "$U_NAME" --region fra --vcpu 8 --no-ssh --delete-after 75m --json > "$U_TMP/created.json"
export U_ID="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["id"])' "$U_TMP/created.json")"
./universe prepare --live
./universe prove --live
./universe close --live
```

Receipts land under runs/. If the connection drops, inspect the inner lab log and machine inventory before starting another session. The controller removes labeled trial resources, and close releases the image cache. Remove only the verified temporary outer host or allow its TTL to expire. No GitHub deployment is involved.

This standalone edition reuses the earlier installer, K3s bridge, guest transport, cashier, Point and timestamp helpers. The search controller, guest retry guard, repair control, SQLite cross-check and exhaustive audit are specific to this edition.
