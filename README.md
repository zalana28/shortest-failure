# Shortest Failure

**One ticket. Two charges. Which steps made the second charge possible?**

A ticket-count test would have passed. The cashier issued exactly one ticket, yet its journal shows two distinct debit references for the same order. Shortest Failure uses **Virtax on Boxd** to replay a synthetic checkout from the same starting state, remove steps, and find the shortest sequence that still charges twice.

[Open the interactive demo](https://zalana28.github.io/shortest-failure/) · [Watch the 60-second video](https://zalana28.github.io/shortest-failure/Shortest-Failure-Boxd.mp4) · [Inspect all 66 trials](universe-shortest/REPORT.md)

[![The Shortest Failure explorer. Four orange tiles mark duplicate charges. Scenario 43 has two debits and one ticket.](Shortest-Failure-Preview.png)](https://zalana28.github.io/shortest-failure/)

## Try to break the result

[Open the demo](https://zalana28.github.io/shortest-failure/) or open `index.html` locally in a browser. The replay reads the recorded trials and also works offline.

1. **Start at 43.** Open **View trace**. Journal entries **112** and **116** show two debits for the same order.
2. **Turn off Upgrade.** The explorer switches to **35**. The retry reaches v1, reuses the first key, and returns the original reference. One debit.
3. **Turn Upgrade back on.** Choose **Compare fix**. This time we keep v2 and change only how the client chooses its retry key. The cashier returns `REPLAY`. One debit again.

Each toggle selects a measured scenario. You can check the failure without a cloud account or run a fresh lab using the instructions below.

## Why four steps?

```text
SEND        The cashier commits a debit and issues a ticket.
  ↓
LOST        The lab withholds the reply. The client still sees a pending order.
  ↓
UPGRADE     A worker Pod observes the checkout endpoint switch from v1 to v2.
  ↓
RETRY       The client sends the same order under a new key. The cashier debits again.
```

The [checkout client](universe-shortest/service.py#L68) deliberately introduces a version-dependent idempotency key. It sends `order` on v1 and `v2/order` on v2. The [cashier](universe-shortest/service.py#L154) deduplicates by that key. It can therefore accept a second payment even though the seat already belongs to the original order.

The full trace also includes a status lookup and a competing buyer. Removing either or both leaves the failure intact. The four failing scenarios are **63, 59, 47 and 43**. Only **43** fails in four steps.

The search kept or dropped each of six events in a fixed order. It ran all **64** combinations, including the empty one. All **42** cases with fewer than four events avoided a double debit. The [verifier](universe-shortest/audit/coverage.py) independently enumerates the combinations and computes the minimum from the recorded effects.

## What Boxd and Virtax each do

**Boxd hosts the lab.** A private, time-limited Boxd machine in Frankfurt supplied 8 vCPUs, 32 GiB of RAM, and access to KVM. The [provisioner](universe-shortest/lab/provision.sh) uses the Boxd CLI to check the machine, copy the lab and execute setup. A [nested Ubuntu VM](universe-shortest/lab/launch.sh) runs a single-node Virtax installation. The operator also ran the verifier on Boxd and checked the inventory after teardown.

**Virtax controls what resets.** The controller captures one Point for the K3s server and one for the worker before the first payment. Each trial restores both nodes onto fresh disks and a dedicated network. The cashier lives on a separate VM outside those restores. Its SQLite database persists across the experiment, with an empty namespace for each trial. That separation lets us reset the checkout while retaining a journal we can audit.

```text
Boxd host  /  nested KVM  /  Virtax 0.1.16

  Server Point ─┐    ┌─ Pair A   server + worker ── namespace A ─┐
                ├───►├─ Pair B   server + worker ── namespace B ─┼─ Cashier VM
  Worker Point ─┘    └─ Pair C   server + worker ── namespace C ─┘   SQLite

  Same two Points      Three fresh pairs per batch                  One journal
```

The controller relays synthetic requests through guest execution. The diagram shows logical data flow. The HTTP version check runs between Pods inside each restored pair. The checkout client itself runs on the worker VM.

| Engineering question | Where to check |
| --- | --- |
| Did each VM come from the intended source? | [Capture both Points](universe-shortest/control.mjs#L116) and [restore with the Virtax SDK](universe-shortest/common.mjs#L162) using `image.point` and `machine.create`. |
| Did the restored application really serve v2? | [Read the endpoint from the worker](universe-shortest/observe.py) and compare it with [the trial record](universe-shortest/experiment.mjs). |
| Could a missing case pass unnoticed? | [Check coverage, VM and disk identity, node readiness and cleanup](universe-shortest/audit/coverage.py). |
| Do the cashier's answers match what it committed? | [Reconstruct the journal](universe-shortest/rules.py) and compare the API data with [a separate read-only SQLite connection](universe-shortest/snapshot.py). |

## Follow the money

These are eight-character prefixes of actual debit references. Compare the two references **within each row**. Every trial started with a fresh pair of VMs and a separate ledger namespace.

| Trial | First payment | Retry | Debits / tickets |
| --- | --- | --- | --- |
| 43 · upgrade | #112 `f9d3418d` | #116 `acca0724` · DEBIT | **2 / 1** |
| 35 · no upgrade | #97 `520680ca` | #100 `520680ca` · REPLAY | 1 / 1 |
| Repeat 43 · fresh pair | #170 `2177f4c3` | #174 `71ff6dfc` · DEBIT | **2 / 1** |
| Repair 43 · stable key on v2 | #171 `f1c77325` | #173 `f1c77325` · REPLAY | **1 / 1** |

[Raw receipt](universe-shortest/evidence/seven-7ce6fbf60c/receipt.json) · [Peak inventory](universe-shortest/records/inventory.txt) · [Boxd test log](universe-shortest/records/boxd-verification.txt) · [Cleanup](universe-shortest/records/cleared.txt)

Run `seven-7ce6fbf60c` completed **22 batches** in **24 min 45 s** of controller time, excluding provisioning. The 64 search trials plus two controls used **132 distinct restored VMs** in total. Peak concurrency was nine guests, counting the original two nodes, the cashier and three restored pairs. The [run report](universe-shortest/REPORT.md) documents three earlier attempts excluded from these totals.

## Verify the recorded run

From the repository root, use Python 3.10+, OpenSSL with timestamp support and a local CA bundle. Set `UNIVERSE_CA` to the bundle path if your environment needs it. These checks run offline.

```sh
cd universe-shortest
shasum -a 256 -c SHA256SUMS
./universe prove
python3 -B -m unittest discover -s tests -v
```

Expect 43 matching files, 22 passing tests and the following verifier results.

```text
coverage 64    shorter 42    minimum 4    failures 4    restores 132
witness  send → lost → upgrade → retry
repeat   DOUBLE_DEBIT
repair   REPLAY
```

The manifest covers the experiment directory. The presentation files and this README sit outside it. RFC 3161 timestamps bind the source and result digests. The operator collected the evidence. The timestamps do not constitute independent provider attestation.

## Run a fresh lab on Boxd

Use the [live runbook](universe-shortest/README.md#optional-fresh-boxd-run) from inside `universe-shortest/`. It requires an authenticated Boxd CLI, a macOS operator environment, nested KVM and a **billable, dedicated private host**. The runbook creates a machine with a 75-minute deletion timer. The inner transport is unencrypted, so keep it private.

`./universe prepare --live` installs the lab. **`./universe prove --live` starts a new experiment.** It writes receipts under `runs/`. Use `./universe close --live` to release the cache after the run. Check the outer host separately and confirm its removal or expiry. Use the offline commands above to review the submitted result without provisioning anything.

## What we built during the hackathon

For Shortest Failure we built the [six-event search and two controls](universe-shortest/experiment.mjs), the client retry guard and stable-key repair, a separate SQLite readback, the exhaustive verifier, [negative tests](universe-shortest/tests/test_minimum.py) and the interactive explorer. The tests deliberately remove trials, duplicate identities and change ledger evidence to check that the verifier rejects bad runs.

We reused the earlier XORATH lab installer, K3s bridge, guest transport, cashier, Virtax Point helpers and timestamp utilities. The [protocol](universe-shortest/README.md) describes the boundary between the application, cluster and controller.

## Scope of the result

The fault is deliberately modeled in a synthetic checkout. No money moved. Four is the observed minimum for this event order and setup, with one search execution per combination. The experiment does not cover arbitrary reorderings, repeated events, every timing or a host crash. The two Points are separate machine captures, with no claim of an atomic cluster snapshot.
