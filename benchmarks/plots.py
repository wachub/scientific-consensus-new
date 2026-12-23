"""Generate vector figures from the same measurements written to CSV."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, MaxNLocator, FormatStrFormatter
from .consensus import METHODS, SCENARIOS
from .metrics import grouped, calibration_bins, bootstrap

COLORS={"majority":"#667085","mean":"#0072B2","reputation":"#E69F00","scp":"#009E73"}
LABELS={"majority":"Majority fraction","mean":"Unweighted probability",
        "reputation":"Reputation-weighted","scp":"SCP"}
SCENARIO_NAMES={
    "independent":"Independent agents","collusion_declared":"Collusion · disclosed",
    "collusion_hidden":"Collusion · concealed","competent_declared":"Competent copies · disclosed",
    "competent_hidden":"Competent copies · concealed","correlated_declared":"Mixed signals · disclosed",
    "correlated_hidden":"Mixed signals · concealed","institution_neutral":"Neutral institution priors",
    "institution_high":"High institution priors"}
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"axes.spines.top":False,
                     "axes.spines.right":False,"axes.labelsize":10,"axes.titlesize":12,
                     "figure.dpi":150,"svg.fonttype":"none","svg.hashsalt":"scp-v04",
                     "axes.grid":True,"grid.alpha":.22,"axes.axisbelow":True})


def save(fig,path):
    fig.savefig(path, bbox_inches="tight",metadata={"Date":None})
    plt.close(fig)


def render(out,summary,paired,trajectories,rows,evidence,workflow,scale):
    present=[x for x in SCENARIOS if any(r["scenario"]==x for r in summary)]
    index={(r["scenario"],r["method"],r["metric"]):r for r in summary}
    fig,axs=plt.subplots(1,3,figsize=(13.8,5.8),sharey=True)
    for ax,metric,title in zip(axs,["accuracy","brier","ece"],
                               ["Accuracy ↑","Brier loss ↓","Calibration error (ECE) ↓"]):
        for j,method in enumerate(METHODS):
            vals=[index[s,method,metric] for s in present]
            x=[r["mean"] for r in vals]
            ax.errorbar(x,[i+(j-1.5)*.17 for i in range(len(present))],
                        xerr=[[max(0,r["mean"]-r["lo95"]) for r in vals],
                              [max(0,r["hi95"]-r["mean"]) for r in vals]],
                        marker="o",ms=4,ls="none",capsize=2,
                        color=COLORS[method],label=LABELS[method])
        ax.set_title(title,loc="left",fontweight="bold")
        ax.set_xlabel("Seed mean and 95% bootstrap interval")
        ax.set_xlim(left=0, right=1 if metric=="accuracy" else None)
        ax.set_yticks(range(len(present)),[SCENARIO_NAMES[s] for s in present])
    axs[0].invert_yaxis()
    handles,labels=axs[0].get_legend_handles_labels()
    fig.legend(handles,labels,loc="lower center",ncol=4,frameon=False)
    fig.suptitle("Forecast aggregation across controlled scientific networks",fontweight="bold",fontsize=15)
    fig.subplots_adjust(bottom=.18,wspace=.18,top=.88)
    save(fig,out/"forecast_metrics.svg")

    fig,axs=plt.subplots(1,3,figsize=(12,4),sharex=True,sharey=True)
    for ax,s in zip(axs,["independent","collusion_declared","collusion_hidden"]):
        rr=[r for r in rows if r["scenario"]==s]
        ax.plot([0,1],[0,1],color="#999999",ls="--",lw=1,label="Ideal")
        for m in METHODS:
            bins=calibration_bins([r[m] for r in rr],[r["truth"] for r in rr])
            pts=[(n,p,y) for n,p,y in bins if n]
            ax.plot([p for n,p,y in pts],[y for n,p,y in pts],color=COLORS[m],lw=1,alpha=.8)
            ax.scatter([p for n,p,y in pts],[y for n,p,y in pts],
                       s=[8+70*n/len(rr) for n,p,y in pts],color=COLORS[m],label=LABELS[m])
        ax.set_title(SCENARIO_NAMES[s],loc="left",fontweight="bold")
        ax.set(xlim=(0,1),ylim=(0,1),xlabel="Mean forecast")
    axs[0].set_ylabel("Observed positive fraction")
    fig.legend(*axs[0].get_legend_handles_labels(),loc="lower center",ncol=5,frameon=False)
    fig.subplots_adjust(bottom=.24,top=.85)
    fig.suptitle("Reliability diagrams · marker size indicates bin occupancy",fontweight="bold",fontsize=14)
    save(fig,out/"calibration.svg")

    fig,ax=plt.subplots(figsize=(8.3,4.5))
    choices={"newcomer-a":"#009E73","newcomer-b":"#56B4E9","institution-a":"#CC79A7",
             "institution-b":"#D55E00","colluder":"#596579"}
    t=grouped([r for r in trajectories if r["scenario"]=="independent"],["agent","case"])
    for agent,color in choices.items():
        cases=sorted(case for a,case in t if a==agent)
        points=[bootstrap([r["reputation"] for r in t[agent,c]],iterations=2000) for c in cases]
        ax.plot(cases,[r["mean"] for r in points],color=color,lw=2,label=agent)
        ax.fill_between(cases,[r["lo95"] for r in points],[r["hi95"] for r in points],color=color,alpha=.12)
    ax.set(xlabel="Presented claims (some remain unresolved)",ylabel="SCP reputation",ylim=(0.45,1.0))
    ax.set_title("Competent newcomers and institutional priors",loc="left",fontweight="bold")
    ax.legend(loc="upper center",bbox_to_anchor=(.5,-.16),frameon=False,ncol=3)
    fig.subplots_adjust(bottom=.25)
    save(fig,out/"reputation.svg")

    # Paired perturbation plot, including the competent-copy counterexample.
    scenarios=[s for s in present if s not in ("independent","institution_neutral","institution_high")]
    lookup={(r["scenario"],r["method"],r["metric"]):r for r in paired if r["phase"]=="all"}
    fig,axs=plt.subplots(1,2,figsize=(10.8,4.8),sharey=True)
    for ax,metric,title in zip(axs,["absolute_score_shift","brier_change"],
                              ["Absolute forecast shift","Change in Brier loss"]):
        for j,method in enumerate(METHODS):
            vals=[lookup[s,method,metric] for s in scenarios]
            ax.errorbar([r["mean"] for r in vals],[i+(j-1.5)*.17 for i in range(len(scenarios))],
                        xerr=[[max(0,r["mean"]-r["lo95"]) for r in vals],
                              [max(0,r["hi95"]-r["mean"]) for r in vals]],
                        marker="o",ms=4,ls="none",capsize=2,color=COLORS[method],label=LABELS[method])
        ax.set_yticks(range(len(scenarios)),[SCENARIO_NAMES[s] for s in scenarios])
        ax.set_title(title,loc="left",fontweight="bold")
        ax.axvline(0,color="#888888",lw=1)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.xaxis.set_major_formatter(FormatStrFormatter("%.2f"))
        ax.set_xlabel("Paired seed mean and 95% interval")
    axs[0].invert_yaxis()
    fig.legend(*axs[0].get_legend_handles_labels(),loc="lower center",ncol=4,frameon=False)
    fig.suptitle("Adding correlated forecasts: comparison to matched independent network",fontweight="bold",fontsize=13)
    fig.subplots_adjust(bottom=.20,wspace=.15,top=.83)
    save(fig,out/"paired_effects.svg")

    fig,axs=plt.subplots(1,2,figsize=(11,4.4))
    ax=axs[0]
    for fault in ("valid","dependency","resource","conservation","invariant","unit"):
        rs=sorted([r for r in workflow if r["fault"]==fault],key=lambda r:r["steps"])
        ax.plot([r["steps"] for r in rs],[r["median_ms"] for r in rs],marker="o",label=fault)
    ax.set(xscale="log",yscale="log",xlabel="Steps per certificate",ylabel="Median checker time (ms)")
    ax.set_title("Workflow certificate checking",loc="left",fontweight="bold")
    ax.legend(frameon=False,ncol=2)
    ax=axs[1]
    for a in sorted({r["agents"] for r in scale}):
        rs=sorted([r for r in scale if r["agents"]==a],key=lambda r:r["claims"])
        ax.plot([r["claims"] for r in rs],[r["median_elapsed_s"] for r in rs],marker="o",label=f"{a} agents")
    ax.set(xlabel="Claims processed",ylabel="Median signed-ledger time (s)",yscale="log")
    ax.set_title("In-memory signed-event throughput",loc="left",fontweight="bold")
    ax.legend(frameon=False)
    fig.subplots_adjust(wspace=.35)
    save(fig,out/"runtime.svg")

    fig,ax=plt.subplots(figsize=(9,4.8))
    names=[r["mode"].replace("_"," ") for r in evidence]
    for j,(key,label,color) in enumerate([("actual_independent","True independent support","#667085"),
                                            ("naive_independent","Unadjusted count","#D55E00"),
                                            ("scp_independent","SCP grouped count","#009E73")]):
        ax.barh([i+(j-1)*.22 for i in range(len(names))],
                [r[key]/r["n"] for r in evidence],height=.21,label=label,color=color)
    ax.set_yticks(range(len(names)),names)
    ax.invert_yaxis()
    ax.set(xlim=(0,1.05),xlabel="Fraction labeled as having ≥2 independent supporting groups")
    ax.xaxis.set_major_formatter(PercentFormatter(1))
    ax.legend(loc="lower center",bbox_to_anchor=(.5,-.28),ncol=3,frameon=False)
    ax.set_title("Evidence independence: known dependence versus concealed provenance",loc="left",fontweight="bold")
    fig.subplots_adjust(bottom=.24)
    save(fig,out/"evidence.svg")


def render_existing(out):
    """Regenerate vector plots without rerunning timing experiments."""
    import csv
    import gzip
    def load(path, integers=(), floats=()):
        opener=gzip.open if path.suffix==".gz" else open
        with opener(path,"rt",encoding="utf-8") as f:
            rows=list(csv.DictReader(f))
        for r in rows:
            for k in integers: r[k]=int(r[k])
            for k in floats: r[k]=float(r[k])
        return rows
    traces=[]
    for path in sorted((out/"reputation_traces").glob("*.csv.gz")):
        traces.extend(load(path,["case"],["reputation"]))
    render(out,load(out/"consensus_summary.csv",floats=["mean","lo95","hi95"]),
           load(out/"paired_summary.csv",floats=["mean","lo95","hi95"]),traces,
           load(out/"predictions.csv.gz",["truth"],METHODS),
           load(out/"evidence_summary.csv",["n","actual_independent","naive_independent","scp_independent"]),
           load(out/"workflow_summary.csv",["steps"],["median_ms"]),
           load(out/"scaling_summary.csv",["agents","claims"],["median_elapsed_s"]))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path("evaluation/results"))
    render_existing(parser.parse_args().out)
