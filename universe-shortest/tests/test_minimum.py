import copy
from itertools import combinations
import json
from pathlib import Path
import unittest

from audit.coverage import STEPS, audit
from service import Client


class ClientTests(unittest.TestCase):
    def test_no_unprompted_retry(self):
        client = Client()
        self.assertEqual(client.call(dict(op="retry")), {"skipped": "armed"})
        r = client.call(dict(op="initial"))
        client.call(dict(op="ack", order=r["order"], debit="first"))
        self.assertEqual(client.call(dict(op="retry")), {"skipped": "done"})

    def test_repair_uses_business_order(self):
        c = Client()
        initial = c.call(dict(op="initial"))
        self.assertEqual(
            c.call(dict(op="retry", revision="v2", stable=True))["key"],
            initial["order"],
        )

    def test_foreign_ack_rejected(self):
        c = Client()
        c.call(dict(op="initial"))
        with self.assertRaises(ValueError):
            c.call(dict(op="ack", order="foreign", debit="first"))


class RecordedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads(
            next(Path("evidence").glob("seven-*/receipt.json")).read_bytes()
        )

    def setUp(self):
        self.r = copy.deepcopy(self.raw)
        self.t = self.r["trials"]
        self.w = next(t for t in self.t if t["kind"] == "search" and t["mask"] == 43)

    def rejected(self):
        with self.assertRaises(ValueError):
            audit(self.r)

    def test_recompute(self):
        result = audit(self.r)
        self.assertEqual(result["coverage"], 64)
        self.assertEqual(result["restores"], 132)
        self.assertEqual(result["minimum"], 4)
        self.assertEqual(result["shorter"], 42)

    def test_independent_exhaustion(self):
        outcomes = {
            tuple(t["events"]): len(
                {
                    x["ref"]
                    for x in t["ledger"]["debits"]
                    if x["payload"]["order"] == self.r["before"]["order"]
                }
            )
            for t in self.t
            if t["kind"] == "search"
        }
        self.assertEqual(len(outcomes), 64)
        for k in range(4):
            for steps in combinations(STEPS, k):
                self.assertLessEqual(outcomes[steps], 1)
        self.assertEqual(outcomes[("send", "lost", "upgrade", "retry")], 2)

    def test_omitted_empty_run(self):
        self.t.remove(next(t for t in self.t if t["mask"] == 0))
        self.rejected()

    def test_missing_replaced_with_duplicate(self):
        self.t[1]["mask"] = self.t[0]["mask"]
        self.rejected()

    def test_disk_reuse(self):
        self.t[1]["record"]["worker"]["disk"] = self.t[0]["record"]["worker"]["disk"]
        self.rejected()

    def test_wrong_point(self):
        self.w["record"]["server"]["point"] = self.r["points"]["worker"]["id"]
        self.rejected()

    def test_vm_reuse(self):
        self.t[1]["record"]["worker"]["vm"] = self.t[0]["record"]["worker"]["vm"]
        self.rejected()

    def test_node_not_ready(self):
        self.w["nodes"]["worker"]["ready"] = False
        self.rejected()

    def test_fake_http(self):
        self.w["http"]["nonce"] = "v1"
        self.rejected()

    def test_different_state(self):
        self.w["initial"]["marker"] = "restarted"
        self.rejected()

    def test_forged_ack(self):
        self.w["delivery"]["status"] = "done"
        self.rejected()

    def test_renamed_payload(self):
        self.w["retry"]["key"] = "other"
        self.rejected()

    def test_dropped_journal(self):
        self.r["db"]["journal"].pop()
        self.rejected()

    def test_hidden_debit(self):
        self.w["ledger"]["debits"].pop()
        self.rejected()

    def test_provider_database_changed(self):
        self.r["db"]["volume"] = "other"
        self.rejected()

    def test_missing_cleanup(self):
        self.r["remaining"][0] = 1
        self.rejected()

    def test_mixed_cashier(self):
        self.w["ledger"]["identity"]["process"] = "other"
        self.rejected()

    def test_fake_repair(self):
        next(t for t in self.t if t["kind"] == "repair")["retry"]["key"] = "changed"
        self.rejected()
