#!/usr/bin/env python3
"""Scientific tradeoff plots from completed precision-v2 analysis, never solver calls."""
import argparse
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def read(path):return json.loads(path.read_text())


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("root",type=Path);args=ap.parse_args();root=args.root
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,"savefig.dpi":180})
    labels={"fp64":"FP64","fp32":"FP32","fp32d":"FP32 Δ","fp16nd":"FP16 adim.","i32q24":"Inteiro Q24",
            "tc16":"Tensor FP16","bfp16tc16":"BFP16 + Tensor","fp32t2":"FP32 · 2 passos","fp32t4":"FP32 · 4 passos",
            "fp32dt2":"FP32 Δ · 2 passos","fp32dt4":"FP32 Δ · 4 passos"}
    colors={"fp64":"#475569","fp32":"#0a497b","fp32d":"#126f9b","fp16nd":"#00856a","i32q24":"#8a6d29",
            "tc16":"#b83b34","bfp16tc16":"#d47728","fp32t2":"#517abc","fp32t4":"#6b54a0","fp32dt2":"#417f5b","fp32dt4":"#7c9b34"}
    qcheck={r["precision"]:r for r in read(root/"fletcher-128-check/records.json")}
    fig,axes=plt.subplots(1,2,figsize=(12.4,6.2),layout="constrained")
    for ax,app,title in zip(axes,("fletcher","hotspot"),("Fletcher · interior 128³ · 500 passos","HotSpot3D · 128³ · 2.000 passos")):
        groups=read(root/f"{app}-benchmark/timing_summary.json");raw=read(root/f"{app}-benchmark/records.json")
        selected={}
        for r in groups:
            if r["size"]!=128:continue
            if r["precision"] not in selected or r["kernel_median_s"]<selected[r["precision"]]["kernel_median_s"]:selected[r["precision"]]=r
        ax.set(xscale="log",yscale="log",xlabel="Mediana da região GPU (ms)",ylabel="Erro máximo / limite de aceitação",title=title)
        ax.axhline(1,color="#8b3432",lw=1,ls="--");ax.grid(which="major",color="#dce2e8",lw=.6)
        for i,(p,r) in enumerate(sorted(selected.items(),key=lambda item:item[1]["kernel_median_s"])):
            if p=="fp64":
                ax.axvline(r["kernel_median_s"]*1000,color=colors[p],ls=":",lw=1.4,label="FP64 · tempo da referência")
                continue  # A zero error has no logarithm; do not invent a plotting floor.
            runs=[v for v in raw if v["precision"]==p and int(v["size"])==128 and v["graph"]==r["graph"] and v["status"]=="ok"]
            if app=="fletcher":
                error=max(qcheck[p]["errors"][f]["max_abs_error_rel_reference_max"] for f in ("p","q"))/.1
            else:error=max(v["errors"]["temperature"]["max_abs_error"] for v in runs)/.001
            error=max(error,1e-14);x=r["kernel_median_s"]*1000
            lo,hi=r["median_bootstrap_p025_s"]*1000,r["median_bootstrap_p975_s"]*1000
            marker="o" if error<=1 else "X";c=colors.get(p,"#777777")
            ax.errorbar(x,error,xerr=[[x-lo],[hi-x]],fmt=marker,color=c,ms=7,capsize=3,label=labels.get(p,p),zorder=3)
        ax.legend(fontsize=8,loc="upper center",bbox_to_anchor=(.5,-.19),ncol=2,frameon=False)
        ymin,ymax=ax.get_ylim();ax.axhspan(1,ymax,color="#f9e9e5",alpha=.3,zorder=-1)
        ax.text(.02,.98,"Abaixo de 1: atende ao erro\nMenor tempo: melhor",transform=ax.transAxes,va="top",fontsize=8,
                bbox=dict(facecolor="white",alpha=.8,edgecolor="none"))
    fig.suptitle("Compromisso observado entre tempo e fidelidade · 20 réplicas",fontsize=15)
    fig.savefig(root/"tempo-fidelidade-128.png");fig.savefig(root/"tempo-fidelidade-128.pdf");plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(12.4,5.4),layout="constrained")
    for ax,app,title in zip(axes,("fletcher","hotspot"),("Fletcher","HotSpot3D")):
        data=read(root/f"{app}-benchmark/timing_summary.json");data=[r for r in data if r["size"]==128]
        precisions=sorted({r["precision"] for r in data});y=list(range(len(precisions)))
        for i,p in enumerate(precisions):
            pair=[next(r for r in data if r["precision"]==p and r["graph"]==g) for g in ("False","True")]
            ax.plot([r["kernel_median_s"]*1000 for r in pair],[i,i],color="#bac5cf",lw=1,zorder=1)
        for graph,marker,c in (("False","o","#90a3b7"),("True","D","#164e7a")):
            values=[next(r for r in data if r["precision"]==p and r["graph"]==graph) for p in precisions]
            x=[r["kernel_median_s"]*1000 for r in values]
            lo=[x[i]-r["median_bootstrap_p025_s"]*1000 for i,r in enumerate(values)]
            hi=[r["median_bootstrap_p975_s"]*1000-x[i] for i,r in enumerate(values)]
            ax.errorbar(x,y,xerr=[lo,hi],fmt=marker,color=c,capsize=2,ms=5,label="com graph" if graph=="True" else "lançamentos usuais")
        ax.set_yticks(y,[labels.get(p,p) for p in precisions]);ax.invert_yaxis()
        ax.set(title=title+" · interior 128³",xlabel="Mediana da região GPU (ms) · escala log",xscale="log")
        ax.grid(axis="x",alpha=.2);ax.set_axisbelow(True)
        ax.legend(fontsize=8,loc="upper center",bbox_to_anchor=(.5,-.18),ncol=2,frameon=False)
    fig.suptitle("CUDA Graphs: comparação de tempos com estados idênticos",fontsize=14)
    fig.savefig(root/"cuda-graphs-128.png");fig.savefig(root/"cuda-graphs-128.pdf");plt.close(fig)
    print(root)


if __name__=="__main__":main()
