# Shortest Failure · measured on Boxd

**4 retained events** is the observed minimum over all 64 order-preserving subsequences. All 42 shorter cases ran without two distinct debit references for the same business order. There were 4 failing search masks.

send → lost → upgrade → retry

One Boxd host in Frankfurt ran one nested Virtax worker. Two original K3s nodes, a separate cashier and three pairs of restored guests ran together. Peak count was nine. Across 22 batches there were 132 distinct restored VM IDs, including the two control pairs. [Inventory capture](records/inventory.txt) · [Trial receipt](evidence/seven-7ce6fbf60c/receipt.json) · [Checks on Boxd](records/boxd-verification.txt) · [Cleanup](records/cleared.txt) · [Account summary](records/boxd.json).

Controller elapsed 1484.577 seconds. Timestamp window from Dec 25 23:15:32 2026 GMT to Dec 25 23:40:27 2026 GMT. Transport retries logged by the controller: 0. The outer host setup and three excluded attempts are excluded from this timing.

| Length | Possible | Measured | Double debit |
|---:|---:|---:|---:|
| 0 | 1 | 1 | 0 |
| 1 | 6 | 6 | 0 |
| 2 | 15 | 15 | 0 |
| 3 | 20 | 20 | 0 |
| 4 | 15 | 15 | 1 |
| 5 | 6 | 6 | 2 |
| 6 | 1 | 1 | 1 |

## Controls and treatment

The original send creates the initial charge. A lost reply leaves the client pending. A retry after the upgrade changes the provider key. The cashier can then record a second debit while retaining a single ticket. Keeping the original key on v2 produced REPLAY with the original reference. In this event model, deleting send or lost prevents a pending retry, deleting upgrade preserves the original key, and deleting retry removes the second request. Lookup and the other buyer cannot create a second charge for this order. This reasoning only applies to the model in the [protocol](README.md).

## Rejected attempts

A control connection broke after 15 complete trials in the first run. A direct VM-to-Pod HTTP read failed in the second. Both controllers reported cleanup. Only 36 trials from the third attempt were locally available before the host expired. All three attempts are excluded. The final controller uses a dedicated reader Pod, caches guest responses by request ID for transport retries and uses the same two Points for every row below. The reader sends a fresh request per clone. Its trial label is recorded locally by the reader. The server returns the version string.

## Trace ledger

The search covers 64 different masks. Repeat and repair are additional checks. Rows with no eligible retry still have fresh VM pairs. The cashier confirms the effects through both the guest service and a separate read-only SQLite connection.

| Trial | Retained events | Version | Original order debits | Tickets | Final cashier response |
|---|---|---|---:|---:|---|
| search-0 | ∅ | v1 | 0 | 0 | BOUND |
| search-1 | send | v1 | 1 | 1 | DEBIT |
| search-2 | lost | v1 | 0 | 0 | BOUND |
| search-3 | send → lost | v1 | 1 | 1 | DEBIT |
| search-4 | probe | v1 | 0 | 0 | UNKNOWN |
| search-5 | send → probe | v1 | 1 | 1 | UNKNOWN |
| search-6 | lost → probe | v1 | 0 | 0 | UNKNOWN |
| search-7 | send → lost → probe | v1 | 1 | 1 | UNKNOWN |
| search-8 | upgrade | v2 | 0 | 0 | BOUND |
| search-9 | send → upgrade | v2 | 1 | 1 | DEBIT |
| search-10 | lost → upgrade | v2 | 0 | 0 | BOUND |
| search-11 | send → lost → upgrade | v2 | 1 | 1 | DEBIT |
| search-12 | probe → upgrade | v2 | 0 | 0 | UNKNOWN |
| search-13 | send → probe → upgrade | v2 | 1 | 1 | UNKNOWN |
| search-14 | lost → probe → upgrade | v2 | 0 | 0 | UNKNOWN |
| search-15 | send → lost → probe → upgrade | v2 | 1 | 1 | UNKNOWN |
| search-16 | rival | v1 | 0 | 1 | DEBIT |
| search-17 | send → rival | v1 | 1 | 1 | SOLD |
| search-18 | lost → rival | v1 | 0 | 1 | DEBIT |
| search-19 | send → lost → rival | v1 | 1 | 1 | SOLD |
| search-20 | probe → rival | v1 | 0 | 1 | DEBIT |
| search-21 | send → probe → rival | v1 | 1 | 1 | SOLD |
| search-22 | lost → probe → rival | v1 | 0 | 1 | DEBIT |
| search-23 | send → lost → probe → rival | v1 | 1 | 1 | SOLD |
| search-24 | upgrade → rival | v2 | 0 | 1 | DEBIT |
| search-25 | send → upgrade → rival | v2 | 1 | 1 | SOLD |
| search-26 | lost → upgrade → rival | v2 | 0 | 1 | DEBIT |
| search-27 | send → lost → upgrade → rival | v2 | 1 | 1 | SOLD |
| search-28 | probe → upgrade → rival | v2 | 0 | 1 | DEBIT |
| search-29 | send → probe → upgrade → rival | v2 | 1 | 1 | SOLD |
| search-30 | lost → probe → upgrade → rival | v2 | 0 | 1 | DEBIT |
| search-31 | send → lost → probe → upgrade → rival | v2 | 1 | 1 | SOLD |
| search-32 | retry | v1 | 0 | 0 | BOUND |
| search-33 | send → retry | v1 | 1 | 1 | DEBIT |
| search-34 | lost → retry | v1 | 0 | 0 | BOUND |
| search-35 | send → lost → retry | v1 | 1 | 1 | REPLAY |
| search-36 | probe → retry | v1 | 0 | 0 | UNKNOWN |
| search-37 | send → probe → retry | v1 | 1 | 1 | UNKNOWN |
| search-38 | lost → probe → retry | v1 | 0 | 0 | UNKNOWN |
| search-39 | send → lost → probe → retry | v1 | 1 | 1 | REPLAY |
| search-40 | upgrade → retry | v2 | 0 | 0 | BOUND |
| search-41 | send → upgrade → retry | v2 | 1 | 1 | DEBIT |
| search-42 | lost → upgrade → retry | v2 | 0 | 0 | BOUND |
| search-43 | send → lost → upgrade → retry | v2 | 2 | 1 | DEBIT |
| search-44 | probe → upgrade → retry | v2 | 0 | 0 | UNKNOWN |
| search-45 | send → probe → upgrade → retry | v2 | 1 | 1 | UNKNOWN |
| search-46 | lost → probe → upgrade → retry | v2 | 0 | 0 | UNKNOWN |
| search-47 | send → lost → probe → upgrade → retry | v2 | 2 | 1 | DEBIT |
| search-48 | rival → retry | v1 | 0 | 1 | DEBIT |
| search-49 | send → rival → retry | v1 | 1 | 1 | SOLD |
| search-50 | lost → rival → retry | v1 | 0 | 1 | DEBIT |
| search-51 | send → lost → rival → retry | v1 | 1 | 1 | REPLAY |
| search-52 | probe → rival → retry | v1 | 0 | 1 | DEBIT |
| search-53 | send → probe → rival → retry | v1 | 1 | 1 | SOLD |
| search-54 | lost → probe → rival → retry | v1 | 0 | 1 | DEBIT |
| search-55 | send → lost → probe → rival → retry | v1 | 1 | 1 | REPLAY |
| search-56 | upgrade → rival → retry | v2 | 0 | 1 | DEBIT |
| search-57 | send → upgrade → rival → retry | v2 | 1 | 1 | SOLD |
| search-58 | lost → upgrade → rival → retry | v2 | 0 | 1 | DEBIT |
| search-59 | send → lost → upgrade → rival → retry | v2 | 2 | 1 | DEBIT |
| search-60 | probe → upgrade → rival → retry | v2 | 0 | 1 | DEBIT |
| search-61 | send → probe → upgrade → rival → retry | v2 | 1 | 1 | SOLD |
| search-62 | lost → probe → upgrade → rival → retry | v2 | 0 | 1 | DEBIT |
| search-63 | send → lost → probe → upgrade → rival → retry | v2 | 2 | 1 | DEBIT |
| repeat-43 | send → lost → upgrade → retry | v2 | 2 | 1 | DEBIT |
| repair-43 | send → lost → upgrade → retry | v2 | 1 | 1 | REPLAY |
