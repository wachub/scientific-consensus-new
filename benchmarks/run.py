"""Run the SCP evaluation. Python -m benchmarks.run --help."""
import argparse
import csv
import gzip
import io
import json
import platform
import sys
from pathlib import Path
from statistics import mean, median
from math import ceil

import cryptography

from .consensus import BASE, SCENARIOS, METHODS, run_consensus, evidence_trial, scaling
from .metrics import grouped, summarize_consensus, paired_sensitivity, bootstrap
from .workflow import workflow_trials


def write_csv(path, rows, compress=False):
    if not rows:
        raise ValueError("cannot write empty table")
    buf=io.StringIO(newline="")
    writer=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if compress:
        path.write_bytes(gzip.compress(buf.getvalue().encode(),mtime=0))
    else:
        path.write_text(buf.getvalue(),encoding="utf-8")


def summarize_evidence(rows):
    results=[]
    for (mode,),cases in grouped(rows,["mode"]).items():
        true_independent=sum(r["true_support_groups"]>=2 for r in cases)
        results.append(dict(mode=mode,n=len(cases),actual_independent=true_independent,
                            naive_independent=sum(r["naive_support_groups"]>=2 for r in cases),
                            scp_independent=sum(r["scp_support_groups"]>=2 for r in cases),
                            naive_false_independent=sum(r["naive_support_groups"]>=2 and r["true_support_groups"]<2 for r in cases),
                            scp_false_independent=sum(r["scp_support_groups"]>=2 and r["true_support_groups"]<2 for r in cases),
                            naive_replicated=sum(r["naive_replicated"] for r in cases),
                            scp_replicated=sum(r["scp_status"]=="REPLICATED_SUPPORT" for r in cases),
                            scp_contested=sum(r["scp_status"]=="CONTESTED" for r in cases),
                            scp_false_truth=sum(r["scp_status"]=="REPLICATED_SUPPORT" and not r["truth"] for r in cases)))
    return results


def summarize_workflow(rows):
    results=[]
    for (steps,fault),cases in sorted(grouped(rows,["steps","fault"]).items()):
        times=sorted(r["runtime_ms"] for r in cases)
        results.append(dict(steps=steps,fault=fault,n=len(cases),
                            correct=sum(r["correct"] for r in cases),
                            accepted=sum(r["accepted"] for r in cases),
                            median_ms=median(times),p95_ms=times[ceil(.95*len(times))-1]))
    return results


def summarize_scaling(rows):
    results=[]
    for (agents,claims),cases in sorted(grouped(rows,["agents","claims"]).items()):
        results.append(dict(agents=agents,claims=claims,repeats=len(cases),
                            events=cases[0]["events"],median_elapsed_s=median(r["elapsed_s"] for r in cases),
                            median_events_per_s=median(r["events_per_s"] for r in cases),
                            median_query_ms=median(r["last_query_ms"] for r in cases)))
    return results


def summarize_trajectory(rows, claims):
    checkpoints=sorted({0,1,claims//4,claims//2,3*claims//4,claims})
    results=[]
    for (scenario,case,agent),rs in grouped(rows,["scenario","case","agent"]).items():
        if case not in checkpoints: continue
        results.append(dict(scenario=scenario,case=case,agent=agent,
                            mean_resolved=mean(r["resolved"] for r in rs),
                            **bootstrap([r["reputation"] for r in rs])))
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=Path("evaluation/reproduced"))
    p.add_argument("--seeds",type=int,default=12,help="number of consecutive independent seeds")
    p.add_argument("--seed-start",type=int,default=0)
    p.add_argument("--claims",type=int,default=80)
    p.add_argument("--evidence-repeats",type=int,default=4)
    p.add_argument("--workflow-repeats",type=int,default=2)
    p.add_argument("--clones",type=int,default=None,help="override clone count in all affected scenarios")
    p.add_argument("--quick",action="store_true",help="small CI smoke run (not the reported experiment)")
    p.add_argument("--no-plots",action="store_true")
    args=p.parse_args()
    if args.quick:
        args.seeds=2;args.claims=8;args.evidence_repeats=1;args.workflow_repeats=1
    if min(args.seeds,args.claims,args.evidence_repeats,args.workflow_repeats)<1 or (args.clones is not None and args.clones<0):
        p.error("counts must be positive (clones can be zero)")
    seeds=list(range(args.seed_start,args.seed_start+args.seeds))
    sizes=[4,16] if args.quick else [4,16,64,128]
    scale_agents=[8,24] if args.quick else [8,32,128]
    scale_claims=[4,8] if args.quick else [10,50]
    scale_seeds=seeds[:min(3,len(seeds))]
    args.out.mkdir(exist_ok=True,parents=True)
    cpu=platform.processor()
    if not cpu and Path("/proc/cpuinfo").exists():
        cpu=next((x.split(":",1)[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines()
                  if x.startswith("model name") and ":" in x),"unknown")
    config=dict(seed_values=seeds, claims_per_seed_scenario=args.claims,
                evidence_repeats=args.evidence_repeats, workflow_repeats=args.workflow_repeats,
                clones_override=args.clones, scenarios={k:list(v) for k,v in SCENARIOS.items()},
                agents=[a.__dict__ for a in BASE], workflow_sizes=sizes,
                scaling_agents=scale_agents,scaling_claims=scale_claims,scaling_seeds=scale_seeds,
                python=sys.version.split()[0],cryptography=cryptography.__version__,
                platform=platform.platform(), processor=cpu,
                timing_scope="in-memory signed ledger; not FastAPI or PostgreSQL")
    (args.out/"config.json").write_text(json.dumps(config,indent=2)+"\n")
    rows=[];trajectories=[]
    for scenario in SCENARIOS:
        for seed in seeds:
            r,t=run_consensus(seed,scenario,args.claims,args.clones)
            rows.extend(r);trajectories.extend(t)
        print(f"completed {scenario}: {len(seeds)*args.claims} claims",flush=True)
    seed_metrics,summary=summarize_consensus(rows)
    paired,paired_summary=paired_sensitivity(rows)
    evidence=[r for seed in seeds for r in evidence_trial(seed,args.evidence_repeats)]
    workflow=workflow_trials(seeds,sizes,args.workflow_repeats)
    print("completed evidence and certificate experiments",flush=True)
    scale=[scaling(seed,a,c) for seed in scale_seeds for a in scale_agents for c in scale_claims]
    tables={
        "consensus_seed_metrics.csv":seed_metrics,"consensus_summary.csv":summary,
        "paired_seed_metrics.csv":paired,"paired_summary.csv":paired_summary,
        "reputation_summary.csv":summarize_trajectory(trajectories,args.claims),
        "evidence_summary.csv":summarize_evidence(evidence),
        "workflow_summary.csv":summarize_workflow(workflow),
        "scaling_runs.csv":scale,"scaling_summary.csv":summarize_scaling(scale),
        "predictions.csv.gz":rows,
        "evidence_trials.csv.gz":evidence,"workflow_trials.csv.gz":workflow,
    }
    for filename,data in tables.items():
        write_csv(args.out/filename,data,filename.endswith(".gz"))
    # Store the large per-claim reputation traces separately by scenario.
    traces=args.out/"reputation_traces"
    traces.mkdir(exist_ok=True)
    for (scenario,),rs in grouped(trajectories,["scenario"]).items():
        write_csv(traces/(scenario+".csv.gz"),rs,True)
    if not args.no_plots:
        from .plots import render
        render(args.out,summary,paired_summary,trajectories,rows,
               tables["evidence_summary.csv"],tables["workflow_summary.csv"],tables["scaling_summary.csv"])
    print(f"wrote {len(rows)} predictions, {len(evidence)} evidence cases, {len(workflow)} certificates to {args.out}",flush=True)
    if any(not r["correct"] for r in workflow):
        # Still write all measurements, then fail so CI never hides discrepancies.
        raise SystemExit("certificate checker disagreed with generated labels")


if __name__=="__main__":
    main()
