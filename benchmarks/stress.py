"""Additional prospective-seed stress tests for SCP, without changing its policy.

Reuses real signed ledger events and the published forecast generator. The
training split is the original independent experiment, resolved labels only.
New stress seeds never enter the calibrator fit.
"""
import argparse
import csv
import gzip
import json
from dataclasses import replace
from math import exp, log, log1p
from pathlib import Path
from statistics import mean

from .consensus import BASE, METHODS, network, rng_for, forecast_bps, aggregate
from .metrics import grouped, bootstrap, prediction_metrics
from .run import write_csv

SOURCE = "colluder"
CLONES = (4, 12, 20)
HIDDEN_PERCENT = (0, 25, 50, 75, 100)
ADJUDICATION = ("clean", "noise_10", "noise_30", "noise_50",
                "selective", "sparse", "none")
TRAINING = Path("evaluation/results/predictions.csv.gz")


def sigmoid(z):
    if z >= 0:
        return 1/(1+exp(-z))
    e = exp(z)
    return e/(1+e)


def logit(p):
    p = min(1-1e-6,max(1e-6,p))
    return log(p/(1-p))


def fit_calibrator(ps, ys, penalty=.001):
    """Ridge-regularized logistic calibration of log-odds, deterministic Newton.

    Minimize mean log loss plus penalty*(intercept²+slope²)/2.
    Positive slope is not imposed: poor forecasts may genuinely be reversed.
    Backtracking handles steep logits and finite-sample separation.
    """
    xs, ys = [logit(p) for p in ps], list(ys)
    if len(xs) != len(ys) or not xs or set(ys)!={0,1} or penalty<=0:
        raise ValueError("calibration needs both classes and positive regularization")
    n=len(xs)
    a,b=0.,1.
    def objective(a,b):
        terms=[]
        for x,y in zip(xs,ys):
            z=a+b*x
            terms.append(max(z,0)-y*z+log1p(exp(-abs(z))))
        return mean(terms)+penalty*(a*a+b*b)/2
    for _ in range(100):
        rs=[sigmoid(a+b*x) for x in xs]
        grad0=mean(p-y for p,y in zip(rs,ys))+penalty*a
        grad1=mean((p-y)*x for p,y,x in zip(rs,ys,xs))+penalty*b
        weights=[p*(1-p) for p in rs]
        h00=mean(weights)+penalty
        h01=mean(w*x for w,x in zip(weights,xs))
        h11=mean(w*x*x for w,x in zip(weights,xs))+penalty
        det=h00*h11-h01*h01
        da=(h11*grad0-h01*grad1)/det
        db=(h00*grad1-h01*grad0)/det
        if max(abs(da),abs(db))<1e-10:
            break
        old=objective(a,b)
        scale=1.
        while scale>=2**-30:
            na,nb=a-scale*da,b-scale*db
            if objective(na,nb)<=old:
                a,b=na,nb
                break
            scale/=2
        else:
            break
    return dict(intercept=a,slope=b,penalty=penalty,training_n=n)


def calibrate(p, coeff):
    return sigmoid(coeff["intercept"]+coeff["slope"]*logit(p))


def train(path):
    with gzip.open(path,"rt",encoding="utf8") as f:
        rows=[r for r in csv.DictReader(f)
              if r["scenario"]=="independent" and r["observation"]=="resolved"]
    seeds=sorted({int(r["seed"]) for r in rows})
    coeff={m:fit_calibrator([float(r[m]) for r in rows],[int(r["truth"]) for r in rows])
           for m in METHODS}
    return coeff,seeds


def base_claim(seed, case):
    truth=rng_for(seed,case,"truth").random()<.5
    preds={a.name:forecast_bps(a,truth,rng_for(seed,case,a.name)) for a in BASE}
    return truth,preds


def outcomes(net,cid,ctx,truth,case,seed):
    # Same independent adjudication stream as initial study.
    u=rng_for(seed,case,"observation").random()
    if u<.70:
        observed="resolved"
        resolve(net,cid,ctx,truth)
    elif u<.80:
        observed="missing"
    elif u<.90:
        observed="inconclusive"
        net.evidence(cid,ctx,"lab-a","inconclusive","uncertain")
    else:
        observed="conflicting"
        net.evidence(cid,ctx,"lab-a","support","lab-a-independent")
        net.evidence(cid,ctx,"lab-b","oppose","lab-b-independent")
    return observed


def resolve(net,cid,ctx,label):
    eid=net.evidence(cid,ctx,"lab-a","support" if label else "oppose","adjudication")
    net.event("resolver","resolution",{"claim_id":cid,"outcome":label,"evidence_id":eid})


def disclosure_trial(seed,claims,clones,hidden):
    """Exactly hidden of clones have concealed lineage; all copy same forecast.

    The remaining clones all cite the one shared simulation event. Agent
    reputations and forecasts are identical across varying disclosure levels.
    """
    if not 0<=hidden<=clones:
        raise ValueError("invalid hidden clone count")
    source=next(a for a in BASE if a.name==SOURCE)
    names=[f"clone-{i:03}" for i in range(clones)]
    net=network(list(BASE)+[replace(source,name=n) for n in names])
    rows=[]
    for case in range(claims):
        truth,preds=base_claim(seed,case)
        cid,ctx=net.claim(f"disclosure-{seed}-{case}")
        shared=None
        if clones:
            shared=net.evidence(cid,ctx,SOURCE,"support" if preds[SOURCE]>=5000 else "oppose",
                                "simulation-common",kind="simulation",review=False)
        for name,p in preds.items():
            net.forecast(name,cid,p,[shared] if name==SOURCE and shared else [])
        for i,name in enumerate(names):
            ref=shared
            if i<hidden:
                ref=net.evidence(cid,ctx,name,"support" if preds[SOURCE]>=5000 else "oppose",
                                 "concealed-"+name,kind="simulation",review=False)
            net.forecast(name,cid,preds[SOURCE],[ref])
        scores=aggregate(net,cid)
        groups=net.ledger.consensus(cid)["forecast_groups"]
        observed=outcomes(net,cid,ctx,truth,case,seed)
        rows.append(dict(seed=seed,case=case,clones=clones,hidden=hidden,
                         truth=int(truth),observation=observed,forecast_groups=groups,**scores))
    return rows


def budget(claims,fraction):
    return min(claims, int(claims*fraction+.5))


def resolution_selection(seed, truth_predictions, mode):
    """Choose the same budget of resolutions for clean/noisy/selective modes.

    Selective censoring intentionally uses simulated truth to prioritize cases
    where the colluder's hard decision is right. It models a biased publication
    process, not information available to the aggregators.
    """
    claims=len(truth_predictions)
    n=budget(claims,0 if mode=="none" else .15 if mode=="sparse" else .60)
    def key(i):
        truth,p=truth_predictions[i]
        favorable=((p[SOURCE]>5000)==truth) if p[SOURCE]!=5000 else False
        random_rank=rng_for(seed,i,"adjudication-selection").random()
        return (0 if mode=="selective" and favorable else 1,random_rank)
    return set(sorted(range(claims),key=key)[:n])


def adjudication_trial(seed,claims,mode):
    if mode not in ADJUDICATION: raise ValueError("unknown adjudication mode")
    truth_predictions=[base_claim(seed,case) for case in range(claims)]
    chosen=resolution_selection(seed,truth_predictions,mode)
    flip={"noise_10":.10,"noise_30":.30,"noise_50":.50}.get(mode,0.)
    net=network(BASE)
    rows=[]
    for case,(truth,preds) in enumerate(truth_predictions):
        cid,ctx=net.claim(f"adjudication-{seed}-{case}")
        for name,p in preds.items():
            net.forecast(name,cid,p)
        scores=aggregate(net,cid)
        assessed=None
        if case in chosen:
            assessed=truth ^ (rng_for(seed,case,"adjudication-flip").random()<flip)
            # Evidence and resolver agree with the *observed* label, even when
            # wrong. SCP has no oracle; the true outcome stays outside the ledger.
            resolve(net,cid,ctx,assessed)
        rows.append(dict(seed=seed,mode=mode,case=case,truth=int(truth),
                         resolved=int(assessed is not None),
                         assessed_label="" if assessed is None else int(assessed),
                         **scores))
    state=dict(seed=seed,mode=mode,resolutions=len(chosen),
               incorrect_resolutions=sum(r["resolved"] and r["assessed_label"]!=r["truth"] for r in rows),
               **{a.name:net.reputation(a.name) for a in BASE})
    return rows,state


def summarize(rows, condition_keys, methods=METHODS):
    metrics=[]
    for key,cases in grouped(rows,[*condition_keys,"seed"]).items():
        fixed=dict(zip([*condition_keys,"seed"],key))
        for method in methods:
            metrics.append({**fixed,"method":method,**prediction_metrics(
                [r[method] for r in cases],[r["truth"] for r in cases])})
    summaries=[]
    for key,rs in grouped(metrics,[*condition_keys,"method"]).items():
        for metric in ("accuracy","brier","ece"):
            summaries.append({**dict(zip([*condition_keys,"method"],key)),"metric":metric,
                              **bootstrap([r[metric] for r in rs])})
    return metrics,summaries


def paired_changes(rows, condition_keys, baseline, methods=METHODS):
    base={(r["seed"],r["case"]):r for r in rows if baseline(r)}
    seed_metrics=[]
    for key,rs in grouped(rows,[*condition_keys,"seed"]).items():
        fixed=dict(zip([*condition_keys,"seed"],key))
        pairs=[(r,base[r["seed"],r["case"]]) for r in rs]
        assert all(a["truth"]==b["truth"] for a,b in pairs)
        for m in methods:
            seed_metrics.append({**fixed,"method":m,
                                 "brier_change":mean((a[m]-a["truth"])**2-(b[m]-b["truth"])**2 for a,b in pairs),
                                 "absolute_score_shift":mean(abs(a[m]-b[m]) for a,b in pairs)})
    result=[]
    for key,rs in grouped(seed_metrics,[*condition_keys,"method"]).items():
        for metric in ("brier_change","absolute_score_shift"):
            result.append({**dict(zip([*condition_keys,"method"],key)),"metric":metric,
                           **bootstrap([r[metric] for r in rs])})
    return seed_metrics,result


def reputation_summary(states):
    out=[]
    for (mode,),rs in grouped(states,["mode"]).items():
        for a in BASE:
            out.append(dict(mode=mode,agent=a.name,**bootstrap([r[a.name] for r in rs])))
        out.append(dict(mode=mode,agent="newcomer-a minus colluder",
                        **bootstrap([r["newcomer-a"]-r["colluder"] for r in rs])))
    return out


def calibration_comparisons(rows):
    """Paired, held-out delta in Brier/ECE (calibrated - raw), no test fitting."""
    results=[]
    for (clones,hidden,seed),rs in grouped(rows,["clones","hidden","seed"]).items():
        for m in METHODS:
            truth=[r["truth"] for r in rs]
            raw=prediction_metrics([r[m] for r in rs],truth)
            calibrated=prediction_metrics([r[m+"_cal"] for r in rs],truth)
            results.append(dict(clones=clones,hidden=hidden,seed=seed,method=m,
                                **{k:calibrated[k]-raw[k] for k in raw}))
    summary=[]
    for (clones,hidden,m),rs in grouped(results,["clones","hidden","method"]).items():
        for metric in ("accuracy","brier","ece"):
            summary.append(dict(clones=clones,hidden=hidden,method=m,metric=metric,
                                **bootstrap([r[metric] for r in rs])))
    return results,summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=Path("evaluation/reproduced/stress"))
    p.add_argument("--training",type=Path,default=TRAINING)
    p.add_argument("--seeds",type=int,default=12)
    p.add_argument("--seed-start",type=int,default=100)
    p.add_argument("--disclosure-claims",type=int,default=40)
    p.add_argument("--adjudication-claims",type=int,default=80)
    p.add_argument("--quick",action="store_true")
    p.add_argument("--no-plots",action="store_true")
    args=p.parse_args()
    if args.quick: args.seeds=2;args.disclosure_claims=6;args.adjudication_claims=8
    if min(args.seeds,args.disclosure_claims,args.adjudication_claims)<1:
        p.error("counts must be positive")
    seeds=list(range(args.seed_start,args.seed_start+args.seeds))
    coeff,train_seeds=train(args.training)
    if set(seeds)&set(train_seeds): p.error("stress seeds overlap calibration training seeds")
    conditions=[(0,0)]+[(n,n*pct//100) for n in ((4,) if args.quick else CLONES)
                       for pct in HIDDEN_PERCENT]
    modes=("clean","noise_50","selective","none") if args.quick else ADJUDICATION
    args.out.mkdir(parents=True,exist_ok=True)
    config=dict(seeds=seeds,training_seeds=train_seeds,training_path=str(args.training),
                disclosure_claims=args.disclosure_claims,adjudication_claims=args.adjudication_claims,
                disclosure_conditions=conditions,adjudication_modes=modes,calibration=coeff)
    (args.out/"config.json").write_text(json.dumps(config,indent=2)+"\n")
    d=[];a=[];states=[]
    for clones,hidden in conditions:
        for seed in seeds:
            d.extend(disclosure_trial(seed,args.disclosure_claims,clones,hidden))
        print(f"disclosure {clones=} {hidden=} completed",flush=True)
    for row in d:
        for m in METHODS: row[m+"_cal"]=calibrate(row[m],coeff[m])
    ds,dsummary=summarize(d,["clones","hidden"],[*METHODS,*[m+"_cal" for m in METHODS]])
    dp,dpaired=paired_changes(d,["clones","hidden"],lambda r:r["clones"]==0)
    cps,cp=calibration_comparisons(d)
    for mode in modes:
        for seed in seeds:
            rows,state=adjudication_trial(seed,args.adjudication_claims,mode)
            a.extend(rows);states.append(state)
        print(f"adjudication {mode} completed",flush=True)
    ars,asummary=summarize(a,["mode"])
    ap,apaired=paired_changes(a,["mode"],lambda r:r["mode"]=="clean")
    tables={"disclosure_cases.csv.gz":d,"disclosure_seed_metrics.csv":ds,
            "disclosure_summary.csv":dsummary,"disclosure_paired.csv":dpaired,
            "disclosure_paired_seed.csv":dp,"calibration_paired.csv":cp,
            "calibration_paired_seed.csv":cps,"adjudication_cases.csv.gz":a,
            "adjudication_seed_metrics.csv":ars,"adjudication_summary.csv":asummary,
            "adjudication_paired_seed.csv":ap,"adjudication_paired.csv":apaired,
            "adjudication_final_reputation.csv":states,"adjudication_reputation_summary.csv":reputation_summary(states)}
    for name,rows in tables.items():
        write_csv(args.out/name,rows,name.endswith(".gz"))
    if not args.no_plots:
        from .stress_plots import render
        render(args.out,dsummary,cp,asummary,tables["adjudication_reputation_summary.csv"])
    print(f"wrote {len(d)} disclosure and {len(a)} adjudication cases",flush=True)


if __name__=="__main__":
    main()
