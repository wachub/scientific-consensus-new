"""Seed-level metrics and paired, nonparametric uncertainty estimates."""
from random import Random
from statistics import mean
from collections import defaultdict
from .consensus import METHODS


def calibration_bins(probabilities, outcomes, n_bins=10):
    bins = [[] for _ in range(n_bins)]
    for p,y in zip(probabilities,outcomes,strict=True):
        if not 0 <= p <= 1:
            raise ValueError("probability out of range")
        bins[min(int(p*n_bins),n_bins-1)].append((p,y))
    return [(len(b),mean(x[0] for x in b),mean(x[1] for x in b)) if b else (0,None,None)
            for b in bins]


def prediction_metrics(probabilities,outcomes):
    ps,ys=list(probabilities),list(outcomes)
    if not ps or len(ps)!=len(ys):
        raise ValueError("metric inputs must have equal nonzero length")
    # A tied decision earns half a correct prediction, equivalent to fair coin.
    correct=[.5 if p==.5 else float((p>.5)==bool(y)) for p,y in zip(ps,ys)]
    bins=calibration_bins(ps,ys)
    return dict(accuracy=mean(correct), brier=mean((p-y)**2 for p,y in zip(ps,ys)),
                ece=sum(n*abs(p-y) for n,p,y in bins if n)/len(ps))


def bootstrap(values, iterations=2000):
    """Percentile bootstrap over independent seed-level observations."""
    vals=list(values)
    if not vals: raise ValueError("empty sample")
    rng=Random(4397)
    draws=sorted(mean(rng.choices(vals,k=len(vals))) for _ in range(iterations))
    return dict(mean=mean(vals),lo95=draws[int(.025*iterations)],
                hi95=draws[min(iterations-1,int(.975*iterations))],n=len(vals))


def grouped(rows, keys):
    data=defaultdict(list)
    for row in rows:
        data[tuple(row[k] for k in keys)].append(row)
    return data


def summarize_consensus(rows):
    by_seed=[]
    for (scenario,seed),cases in grouped(rows,["scenario","seed"]).items():
        ys=[r["truth"] for r in cases]
        for method in METHODS:
            result=prediction_metrics([r[method] for r in cases],ys)
            by_seed.append(dict(scenario=scenario,seed=seed,method=method,**result))
    summary=[]
    for (scenario,method),cases in grouped(by_seed,["scenario","method"]).items():
        for metric in ("accuracy","brier","ece"):
            summary.append(dict(scenario=scenario,method=method,metric=metric,
                                **bootstrap([r[metric] for r in cases])))
    return by_seed,summary


def paired_sensitivity(rows):
    """Paired across scenario + seed + claim, not independent claim resampling."""
    base={(r["seed"],r["case"]):r for r in rows if r["scenario"]=="independent"}
    neutral={(r["seed"],r["case"]):r for r in rows if r["scenario"]=="institution_neutral"}
    results=[]
    for (scenario,seed),cases in grouped(rows,["scenario","seed"]).items():
        if scenario in ("independent","institution_neutral"): continue
        comparison=neutral if scenario=="institution_high" else base
        for method in METHODS:
            pairs=[(r,comparison[r["seed"],r["case"]]) for r in cases]
            assert all(r["truth"]==b["truth"] for r,b in pairs)
            for phase,subset in (("all",pairs),("first_quarter",pairs[:max(1,len(pairs)//4)]),
                                 ("last_quarter",pairs[-max(1,len(pairs)//4):])):
                results.append(dict(scenario=scenario,seed=seed,method=method,phase=phase,
                                    absolute_score_shift=mean(abs(r[method]-b[method]) for r,b in subset),
                                    brier_change=mean((r[method]-r["truth"])**2-(b[method]-b["truth"])**2 for r,b in subset)))
    summary=[]
    for (scenario,method,phase),cases in grouped(results,["scenario","method","phase"]).items():
        for metric in ("absolute_score_shift","brier_change"):
            summary.append(dict(scenario=scenario,method=method,phase=phase,metric=metric,
                                **bootstrap([r[metric] for r in cases])))
    return results,summary
