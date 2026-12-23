import gzip
import tempfile
import unittest
from pathlib import Path

from benchmarks.consensus import METHODS, BASE, network
from benchmarks.stress import (adjudication_trial, disclosure_trial, fit_calibrator,
                               calibrate, resolution_selection, base_claim, train)
from benchmarks.run import write_csv
from benchmarks.metrics import prediction_metrics


class StressTests(unittest.TestCase):
    def test_partial_disclosure_pairing(self):
        base=disclosure_trial(100,6,0,0)
        known=disclosure_trial(100,6,4,0)
        partial=disclosure_trial(100,6,4,3)
        wider=disclosure_trial(100,6,12,3)
        hidden=disclosure_trial(100,6,4,4)
        for a,b,c,d,e in zip(base,known,partial,wider,hidden):
            self.assertEqual([a["truth"],a["observation"]],[e["truth"],e["observation"]])
            self.assertAlmostEqual(a["scp"],b["scp"])
            self.assertAlmostEqual(c["scp"],d["scp"])
            self.assertEqual(c["forecast_groups"],15)
            self.assertAlmostEqual(e["scp"],e["reputation"])
            for m in ("majority","mean","reputation"):
                self.assertAlmostEqual(b[m],c[m])
                self.assertAlmostEqual(c[m],e[m])

    def test_exact_copy_formula_against_signed_ledger(self):
        from dataclasses import replace
        source=BASE[-1]
        fs=[*BASE,replace(source,name="copy-visible"),replace(source,name="copy-hidden")]
        net=network(fs)
        cid,ctx=net.claim("formula")
        shared=net.evidence(cid,ctx,source.name,"oppose","shared",kind="simulation",review=False)
        hidden=net.evidence(cid,ctx,"copy-hidden","oppose","hidden",kind="simulation",review=False)
        p=.1
        for a in BASE:
            net.forecast(a.name,cid,1000 if a==source else 8000,[shared] if a==source else [])
        net.forecast("copy-visible",cid,1000,[shared])
        net.forecast("copy-hidden",cid,1000,[hidden])
        W=sum(net.reputation(a.name) for a in BASE if a!=source)
        A=.8*W;w=net.reputation(source.name)
        expected=(A+2*w*p)/(W+2*w)
        self.assertAlmostEqual(net.ledger.consensus(cid)["score"],expected)

    def test_adjudication_budget_and_no_oracle_leakage(self):
        clean,c=adjudication_trial(101,20,"clean")
        noisy,n=adjudication_trial(101,20,"noise_50")
        selective,s=adjudication_trial(101,20,"selective")
        none,z=adjudication_trial(101,20,"none")
        self.assertEqual(c["resolutions"],12)
        self.assertEqual(n["resolutions"],12)
        self.assertEqual(s["resolutions"],12)
        self.assertEqual(z["resolutions"],0)
        self.assertEqual(n["incorrect_resolutions"],sum(r["resolved"] and r["assessed_label"]!=r["truth"] for r in noisy))
        self.assertEqual(c["incorrect_resolutions"],0)
        self.assertEqual(z["newcomer-a"],.5)
        self.assertEqual(z["institution-a"],.65)
        for rows in (noisy,selective,none):
            for x,y in zip(rows,clean):
                self.assertEqual(x["truth"],y["truth"])
                self.assertEqual(x["majority"],y["majority"])
                self.assertEqual(x["mean"],y["mean"])
            self.assertAlmostEqual(rows[0]["scp"],clean[0]["scp"])

    def test_selection_is_matched_but_informative(self):
        data=[base_claim(100,i) for i in range(80)]
        clean=resolution_selection(100,data,"clean")
        selective=resolution_selection(100,data,"selective")
        self.assertEqual(len(clean),len(selective))
        favored=lambda chosen:sum((data[i][1]["colluder"]>5000)==data[i][0] for i in chosen)
        self.assertGreaterEqual(favored(selective),favored(clean))

    def test_calibrator_fits_only_selected_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"training.csv.gz"
            rows=[]
            for seed,y,score,scenario,obs in [
                    (0,0,.3,"independent","resolved"),(1,1,.7,"independent","resolved"),
                    (2,0,.8,"independent","missing"),(3,1,.2,"collusion_hidden","resolved")]:
                rows.append(dict(seed=seed,truth=y,scenario=scenario,observation=obs,**dict.fromkeys(METHODS,score)))
            write_csv(p,rows,True)
            fit,seeds=train(p)
            self.assertEqual(seeds,[0,1])
            self.assertTrue(all(c["training_n"]==2 for c in fit.values()))
        scores=[.30,.35,.65,.70];truth=[0,0,1,1]
        fit=fit_calibrator(scores,truth)
        transform=[calibrate(p,fit) for p in scores]
        self.assertLess(prediction_metrics(transform,truth)["brier"],
                        prediction_metrics(scores,truth)["brier"])
        self.assertTrue(0<transform[0]<transform[-1]<1)
        with self.assertRaises(ValueError):
            fit_calibrator([.5,.6],[1,1])
