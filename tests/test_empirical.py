"""Published-data ingestion and real-ledger regression tests (offline)."""
from pathlib import Path
import tempfile
import unittest

from benchmarks.empirical import (COPIES, SOURCE, heldout_study, ratio, support_study)
from benchmarks.empirical_data import DATA, SAMPLES, load_data, verify_workbook
from scp.core import Agent, Ledger
from scp.wire import digest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


class EmpiricalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = load_data()

    def test_pinned_complete_extract(self):
        self.assertEqual(len(self.rows), 272)
        self.assertEqual(len({r["workbook"] for r in self.rows}), 34)
        self.assertEqual(len({r["location"] for r in self.rows}), 9)
        self.assertEqual(len({r["institution_block"] for r in self.rows}), 8)
        self.assertEqual({r["sample"] for r in self.rows}, set(SAMPLES))
        self.assertEqual(str(ratio(self.rows[0])), "135/38")
        self.assertEqual(len(SOURCE["files"]), 34)
        with self.assertRaisesRegex(ValueError, "checksum"):
            verify_workbook(b"wrong data", SOURCE["files"][0])
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "corrupted.csv"
            p.write_bytes((DATA / "od_endpoints.csv").read_bytes() + b"\n")
            with self.assertRaisesRegex(ValueError, "checksum"):
                load_data(p)

    def test_real_claims_grouping_and_signed_replay(self):
        results, journals = support_study(self.rows, audit=True, samples=("EVC -",),
                                          thresholds=(1, 4))
        indexed = {(r["mode"], r["stage"], r["threshold"]): r for r in results}
        original = indexed["site_range", "original", 1]
        copies = indexed["site_range", "duplicated", 1]
        central = indexed["site_range", "central_reupload", 1]
        self.assertEqual((original["records"], original["supporting_empirical_groups"]), (9, 8))
        self.assertEqual((copies["records"], copies["supporting_empirical_groups"]), (18, 8))
        self.assertEqual((central["records"], central["supporting_empirical_groups"]), (27, 1))
        self.assertEqual(original["status"], "UNASSESSED")
        self.assertEqual(indexed["site_range", "original", 4]["status"], "CONTESTED")
        self.assertEqual(indexed["location_range", "original", 1]["supporting_empirical_groups"], 9)
        self.assertEqual(indexed["shared_origin_range", "original", 1]["supporting_empirical_groups"], 1)
        self.assertEqual(indexed["run_point", "original", 1]["records"], 34)
        journal = journals["site_range"]
        registry = {name: Agent(Ed25519PublicKey.from_public_bytes(bytes.fromhex(a["public_key"])),
                                a["group"], frozenset(a["roles"]), a["prior_bps"])
                    for name, a in journal["registry"].items()}
        ledger = Ledger(registry)
        for event in journal["events"]:
            ledger.append(event)
        self.assertEqual(ledger.consensus(original["claim_id"])["supporting_empirical_groups"], 1)
        self.assertFalse(ledger.resolutions)
        self.assertFalse(ledger.forecasts.get(original["claim_id"]))
        self.assertTrue(all(digest(v) == k for k, v in journal["artifacts"].items()))
        self.assertTrue(all(e["artifact_sha256"] in journal["artifacts"] for e in ledger.evidence.values()))

    def test_heldout_labels_do_not_change_forecasts_and_all_sources_copied(self):
        kwargs = dict(samples=("EVC -",), thresholds=(4,), heldout_blocks={"Amsterdam"})
        clean = heldout_study(self.rows, **kwargs)
        perturbed = [{**r, "od24": "1000"} if r["institution_block"] == "Amsterdam" else r
                     for r in self.rows]
        changed = heldout_study(perturbed, **kwargs)
        self.assertEqual(len(clean), 4 * (1 + 7))
        self.assertEqual({r["source"] for r in clean if r["stage"] == "duplicated"},
                         {r["institution_block"] for r in self.rows} - {"Amsterdam"})
        self.assertTrue(all(a["probability"] == b["probability"] for a,b in zip(clean, changed)))
        self.assertTrue(any(a["heldout_positive"] != b["heldout_positive"] for a,b in zip(clean, changed)))
        self.assertTrue(all(r["forecast_groups"] == 7 for r in clean))
        self.assertTrue(all(r["abs_score_change"] < 1e-12 for r in clean if r["method"] == "scp"))
        self.assertGreater(COPIES, 0)


if __name__ == "__main__":
    unittest.main()
