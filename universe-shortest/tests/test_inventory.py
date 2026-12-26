import json
from pathlib import Path
import unittest


class Inventory(unittest.TestCase):
    def test_match_live_capture(self):
        d = json.loads(next(Path("evidence").glob("seven-*/receipt.json")).read_bytes())
        lines = Path("records/inventory.txt").read_text().splitlines()
        machines = [x.split() for x in lines if x.startswith("mch_")]
        self.assertEqual(len(machines), 9)
        self.assertTrue(
            all(x[3] == "running" and x[1].startswith(d["id"] + "-") for x in machines)
        )
        self.assertIn(
            sorted(x[0] for x in machines), [b["active"] for b in d["batches"]]
        )
        points = [x.split() for x in lines if x.startswith("pnt_")]
        self.assertEqual(
            {(x[0], x[2], x[4]) for x in points},
            {(v["id"], v["of"], "yes") for v in d["points"].values()},
        )
