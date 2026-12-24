"""Vector figures for the additional stress experiments."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import PercentFormatter
from .consensus import METHODS
from .plots import COLORS, LABELS, save

MODE_LABELS={"clean":"Clean · 60%","noise_10":"10% label noise",
             "noise_30":"30% label noise","noise_50":"50% label noise",
             "selective":"Selective · 60%","sparse":"Clean · 15%","none":"No adjudication"}


def matrix(ax,rows,lookup,ns,percent,metric,title,*,kind="accuracy"):
    vals=np.array([[lookup[n,n*pct//100,metric] for pct in percent] for n in ns])
    if kind=="accuracy":
        cmap="viridis";lo,hi=0,1
    elif kind=="brier":
        cmap="magma_r";lo,hi=0,max(.30,float(vals.max()))
    else:
        cmap="coolwarm";hi=max(abs(vals.min()),abs(vals.max()),.01);lo=-hi
    im=ax.imshow(vals,vmin=lo,vmax=hi,cmap=cmap,aspect="auto")
    for y,n in enumerate(ns):
        for x,pct in enumerate(percent):
            val=vals[y,x]
            c=im.cmap(im.norm(val))
            lum=.2126*c[0]+.7152*c[1]+.0722*c[2]
            ax.text(x,y,f"{val*100:.1f}%" if kind=="accuracy" else f"{val:+.3f}" if kind=="delta" else f"{val:.3f}",
                    ha="center",va="center",fontweight="bold",color="black" if lum>.6 else "white")
    ax.set_xticks(range(len(percent)),[f"{p}%" for p in percent])
    ax.set_yticks(range(len(ns)),[str(n) for n in ns])
    ax.set_xlabel("Fraction of duplicate identities with concealed lineage")
    ax.set_ylabel("Added duplicate identities")
    ax.set_title(title,loc="left",fontweight="bold")
    ax.grid(False)
    return im


def render(out,dsummary,calibration,adjudication,reputation):
    lookup={(r["clones"],r["hidden"],r["method"],r["metric"]):r for r in dsummary}
    ns=sorted({r["clones"] for r in dsummary if r["clones"]>0})
    perc=(0,25,50,75,100)
    # One heatmap per estimator, common [0,1] scale.
    fig,axs=plt.subplots(2,2,figsize=(11.5,6.6))
    for ax,method in zip(axs.flat,METHODS):
        l={(n,h,metric):r["mean"] for (n,h,m,metric),r in lookup.items() if m==method}
        im=matrix(ax,dsummary,l,ns,perc,"accuracy",LABELS[method])
        base=lookup[0,0,method,"accuracy"]["mean"]
        ax.set_title(f"{LABELS[method]} · clean {100*base:.1f}%",loc="left",fontweight="bold")
    fig.suptitle("Accuracy under increasing duplicate identities and concealed provenance",fontsize=15,fontweight="bold")
    fig.subplots_adjust(top=.86,hspace=.55,wspace=.38)
    save(fig,out/"disclosure_accuracy.svg")

    # Brier comparison raw/calibrated SCP using a common color scale for raw
    # and calibrated scores; separate diverging scale for paired differences.
    l={(r["clones"],r["hidden"],r["metric"]):r["mean"] for r in calibration if r["method"]=="scp"}
    fig,ax=plt.subplots(figsize=(8.2,3.9))
    matrix(ax,calibration,l,ns,perc,"brier","SCP: calibrated Brier minus original Brier",kind="delta")
    fig.suptitle("Calibration learned on separate seeds; lower (negative) is better",fontweight="bold",fontsize=13)
    fig.subplots_adjust(top=.78,bottom=.19)
    save(fig,out/"calibration_transfer.svg")

    modes=list(dict.fromkeys(r["mode"] for r in adjudication))
    idx={(r["mode"],r["method"],r["metric"]):r for r in adjudication}
    fig,axs=plt.subplots(1,2,figsize=(11,4.8),sharey=True)
    for ax,metric,title in zip(axs,("accuracy","brier"),("Prediction accuracy ↑","Brier loss ↓")):
        for j,m in enumerate(METHODS):
            rs=[idx[s,m,metric] for s in modes]
            ax.errorbar([r["mean"] for r in rs],[i+(j-1.5)*.16 for i in range(len(modes))],
                        xerr=[[max(0,r["mean"]-r["lo95"]) for r in rs],
                              [max(0,r["hi95"]-r["mean"]) for r in rs]],
                        color=COLORS[m],marker="o",ms=4,ls="none",capsize=2,label=LABELS[m])
        ax.set_yticks(range(len(modes)),[MODE_LABELS[m] for m in modes])
        ax.set_title(title,loc="left",fontweight="bold")
        ax.set_xlabel("Seed mean and 95% bootstrap interval")
        if metric=="accuracy": ax.xaxis.set_major_formatter(PercentFormatter(1))
    axs[0].invert_yaxis()
    fig.suptitle("Adjudication stress: predictions are scored against external ground truth",fontweight="bold",fontsize=13)
    fig.legend(*axs[0].get_legend_handles_labels(),loc="lower center",ncol=4,frameon=False)
    fig.subplots_adjust(top=.84,bottom=.20,wspace=.22)
    save(fig,out/"adjudication_metrics.svg")

    idx={(r["mode"],r["agent"]):r for r in reputation}
    fig,ax=plt.subplots(figsize=(9.0,4.5))
    agents={"newcomer-a":"#009E73","institution-a":"#CC79A7","institution-b":"#D55E00","colluder":"#596579"}
    for j,(agent,color) in enumerate(agents.items()):
        rs=[idx[s,agent] for s in modes]
        ax.errorbar([r["mean"] for r in rs],[i+(j-1.5)*.17 for i in range(len(modes))],
                    xerr=[[max(0,r["mean"]-r["lo95"]) for r in rs],
                          [max(0,r["hi95"]-r["mean"]) for r in rs]],
                    color=color,marker="o",ms=5,ls="none",capsize=2,label=agent)
    ax.set_yticks(range(len(modes)),[MODE_LABELS[m] for m in modes]);ax.invert_yaxis()
    ax.set(xlabel="Final reputation (mean and 95% seed interval)",xlim=(0,1))
    ax.set_title("Reputation depends on adjudication integrity and selection",fontweight="bold",loc="left")
    ax.legend(loc="upper center",bbox_to_anchor=(.5,-.17),ncol=4,frameon=False)
    fig.subplots_adjust(bottom=.23)
    save(fig,out/"adjudication_reputation.svg")


def render_existing(out):
    import csv
    def load(name,ints=()):
        with open(out/name,encoding="utf8") as f: rs=list(csv.DictReader(f))
        for r in rs:
            for k in ("mean","lo95","hi95"): r[k]=float(r[k])
            for k in ints:r[k]=int(r[k])
        return rs
    render(out,load("disclosure_summary.csv",("clones","hidden")),
           load("calibration_paired.csv",("clones","hidden")),
           load("adjudication_summary.csv"),load("adjudication_reputation_summary.csv"))


if __name__=="__main__":
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=Path("evaluation/stress_results"))
    render_existing(p.parse_args().out)
