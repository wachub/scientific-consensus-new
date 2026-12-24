import unittest
from copy import deepcopy

from benchmarks.consensus import run_consensus, evidence_trial, scaling
from benchmarks.metrics import prediction_metrics, bootstrap, paired_sensitivity
from benchmarks.workflow import FAULTS, fixture, mutant, workflow_trials
from scp.plans import verify_plan


class BenchmarkTests(unittest.TestCase):
    def test_pairing_and_real_correlation_adjustment(self):
        base,_=run_consensus(2,"independent",10)
        known,_=run_consensus(2,"collusion_declared",10)
        hidden,_=run_consensus(2,"collusion_hidden",10)
        for a,b,c in zip(base,known,hidden):
            self.assertEqual(a["truth"],b["truth"])
            self.assertEqual(a["observation"],c["observation"])
            self.assertAlmostEqual(a["scp"],a["reputation"])
            self.assertAlmostEqual(a["scp"],b["scp"])
            for m in ("majority","mean","reputation"):
                self.assertAlmostEqual(b[m],c[m])
            self.assertAlmostEqual(c["scp"],c["reputation"])
            self.assertEqual(b["forecast_groups"],12)
            self.assertEqual(c["forecast_groups"],22)

    def test_reproducible_and_no_update_on_unresolved_claim(self):
        rows,trajectory=run_consensus(3,"institution_high",16)
        self.assertEqual((rows,trajectory),run_consensus(3,"institution_high",16))
        by={(r["case"],r["agent"]):r for r in trajectory}
        self.assertEqual(by[0,"institution-a"]["reputation"],.7)
        self.assertEqual(by[0,"newcomer-a"]["reputation"],.5)
        for i,r in enumerate(rows):
            if r["observation"]!="resolved":
                self.assertEqual(by[i,"newcomer-a"]["reputation"],
                                 by[i+1,"newcomer-a"]["reputation"])

    def test_evidence_ground_truth_not_declared_provenance(self):
        rows={r["mode"]:r for r in evidence_trial(0,1)}
        for mode in ("duplicate_artifact","shared_root"):
            self.assertEqual(rows[mode]["true_support_groups"],1)
            self.assertEqual(rows[mode]["scp_support_groups"],1)
            self.assertEqual(rows[mode]["naive_support_groups"],2)
        self.assertEqual(rows["concealed"]["scp_support_groups"],2)
        self.assertEqual(rows["concealed"]["true_support_groups"],1)
        self.assertEqual(rows["independent_erroneous"]["truth"],0)
        self.assertEqual(rows["independent_erroneous"]["scp_status"],"REPLICATED_SUPPORT")
        self.assertEqual(rows["conflicting"]["scp_status"],"CONTESTED")
        self.assertEqual(rows["unreviewed"]["scp_status"],"PROVISIONAL")

    def test_workflow_labels_and_nonmutation(self):
        for n in (4,16):
            p=fixture(13,n)
            before=deepcopy(p)
            self.assertEqual(verify_plan(p)["status"],"CONDITIONAL_VALID")
            for fault in FAULTS:
                mutant(p,fault,13)
            self.assertEqual(p,before)
        rows=workflow_trials([0,1],[4,16],1)
        self.assertEqual(len(rows),len(FAULTS)*4)
        self.assertTrue(all(r["correct"] for r in rows),rows)
        expected_codes={"valid":"CONDITIONAL_VALID","dependency":"schedule violates a dependency",
                        "resource":"INSUFFICIENT_RESOURCE","unit":"incompatible unit dimensions",
                        "capacity":"CAPACITY_EXCEEDED","conservation":"CONSERVATION_VIOLATED",
                        "invariant":"INVARIANT_VIOLATED","fact_invariant":"FACT_INVARIANT_VIOLATED",
                        "unknown":"UNKNOWN_RESOURCE","goal":"GOAL_UNPROVED"}
        self.assertTrue(all(r["code"]==expected_codes[r["fault"]] for r in rows),rows)

    def test_metrics_and_paired_comparison(self):
        metrics=prediction_metrics([0.,.5,1.],[0,1,1])
        self.assertAlmostEqual(metrics["accuracy"],2.5/3)
        self.assertAlmostEqual(metrics["brier"],.25/3)
        self.assertAlmostEqual(metrics["ece"],.5/3)
        self.assertEqual(bootstrap([2,2,2]),dict(mean=2,lo95=2,hi95=2,n=3))
        b,_=run_consensus(0,"independent",4)
        k,_=run_consensus(0,"collusion_declared",4)
        raw,_=paired_sensitivity(b+k)
        self.assertTrue(all(abs(r["absolute_score_shift"])<1e-12
                            for r in raw if r["method"]=="scp"))

    def test_scaling_core_path(self):
        row=scaling(0,4,3)
        self.assertEqual(row["events"],3*(4+4))
        self.assertGreater(row["events_per_s"],0)
