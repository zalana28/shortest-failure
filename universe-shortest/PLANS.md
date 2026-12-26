# Shortest Failure
Goal for infrastructure reviewers: compute the minimum number of events leading to two cashier debits for one order in an order-preserving subsequence of send, lost, probe, upgrade, rival, retry.
Use a separate edition, synthetic payments, one dedicated TTL Boxd host and real two-node restores. Keep the other editions untouched and local. No release.
1. Freeze an armed K3s server/worker pair. Define lost as withholding the reply to send. Delivery is the default. A retry without a missing response is inapplicable. Log suppressed actions. Probe is a cashier lookup.
2. Restore both nodes from that pair of Points for every mask, including the empty case. Bind each to a fresh ledger namespace on the same cashier. Observe the actual checkout revision from the worker. Include one repeat and a stable-key repair control.
3. Check all masks, restore identities, readiness and ledger effects with ./universe prove. Incomplete coverage fails closed. Compare all shorter traces, not just single deletions. Save the raw receipts and check cleanup.
Scope ends at this fixed alphabet, ordering and setup. Other orderings, timings and arbitrary inputs remain open. Recover infrastructure failures without treating incomplete trials as negatives.
