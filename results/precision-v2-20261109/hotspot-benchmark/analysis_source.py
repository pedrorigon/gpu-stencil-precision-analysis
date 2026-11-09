#!/usr/bin/env python3
"""Reproducible post-analysis of run_precision_v2 campaigns (never runs a solver).

Computes full-state errors from saved values, timing summaries, and common-scale
GIFs. Validation timings never enter performance tables. Nonfinite values remain
visible and invalidate accuracy. No outlier filtering or automatic exclusions.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import SymLogNorm, LogNorm, PowerNorm
import numpy as np
from PIL import Image
import PIL

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_propagation import read_values


def read_state(path):
    desc = json.loads(path.with_suffix(".json").read_text())
    a = read_values(str(path), desc["dtype"]).astype(np.float64)
    a = a / float(desc.get("scale", 1)) + float(desc.get("offset", 0))
    shape = (desc["nz"], desc["ny"], desc["nx"])
    if a.size != np.prod(shape): raise ValueError(f"invalid state size: {path}")
    return a.reshape(shape)


def errors(ref, candidate):
    if ref.shape != candidate.shape: raise ValueError("state shapes differ")
    good = np.isfinite(ref) & np.isfinite(candidate)
    valid = bool(good.all())
    r, c = ref[good], candidate[good]
    d = c-r
    norm = np.linalg.norm(r)
    maxref = np.max(np.abs(r)) if r.size else 0
    den = np.linalg.norm(r)*np.linalg.norm(c)
    return {"finite":valid, "nonfinite_candidate":int((~np.isfinite(candidate)).sum()),
            "relative_l2_error":float(np.linalg.norm(d)/norm) if valid and norm else None,
            "max_abs_error":float(np.max(np.abs(d))) if valid and d.size else None,
            "max_abs_error_rel_reference_max":float(np.max(np.abs(d))/maxref) if valid and maxref else None,
            "cosine_similarity":float(np.dot(r,c)/den) if valid and den else None,
            "rmse":float(np.sqrt(np.mean(d*d))) if valid and d.size else None,
            "reference_max_abs":float(maxref), "candidate_max_abs":float(np.max(np.abs(c))) if c.size else None}


def planes(directory, field):
    sub = "states_q" if field=="q" else "states"
    root = directory/sub
    m = json.loads((root/"manifest.json").read_text())
    def get(step):
        a = read_values(str(root/f"step_{step:08d}.bin"),m["dtype"])
        lo = m["nx"]*m["ny"]
        return a[lo:lo+m["nx"]*m["nz"]].reshape(m["nz"],m["nx"])
    return m,get


def render_gif(refdir, directory, field, dest, precision, app, maxframes):
    rm,rget=planes(refdir,field);cm,cget=planes(directory,field)
    if any(cm.get(k)!=rm.get(k) for k in ("nx","ny","nz","steps")):raise ValueError("sample grids/times differ")
    steps=cm["steps"]
    if not steps:return
    select=np.unique(np.linspace(0,len(steps)-1,min(maxframes,len(steps))).astype(int))
    peak=max(float(np.nanmax(np.abs(rget(steps[i])))) for i in select)
    if app=="fletcher":norm=SymLogNorm(linthresh=max(peak*1e-4,1e-20),vmin=-peak,vmax=peak);cmap="RdBu_r"
    else:
        low=min(float(np.nanmin(rget(steps[i]))) for i in select)
        norm=PowerNorm(.25,vmin=low,vmax=peak);cmap="inferno"
    errornorm=LogNorm(max(peak*1e-12,1e-20),max(peak,1e-10))
    fig,axs=plt.subplots(1,3,figsize=(10.2,3.5),layout="constrained")
    fig.set_facecolor("#f8fafc")
    artists=[]
    for ax,title,n,c in zip(axs,("FP64",precision,f"|{field} − {field}64|"),(norm,norm,errornorm),(cmap,cmap,"magma")):
        ax.set_title(title,fontsize=11);ax.set_xticks([]);ax.set_yticks([])
        cmx=plt.get_cmap(c).copy();cmx.set_bad("#ff00ff")
        im=ax.imshow(np.zeros((cm["nz"],cm["nx"])),norm=n,cmap=cmx,origin="lower",interpolation="nearest")
        bar=fig.colorbar(im,ax=ax,fraction=.045,pad=.025)
        if app=="hotspot3d" and len(artists)<2:
            ticks=[norm.vmin]+[v for v in (81,100,200) if norm.vmin<v<norm.vmax]+[norm.vmax]
            bar.set_ticks(ticks)
        artists.append(im)
    frames=[]
    for i in select:
        step=steps[i];r=rget(step);c=cget(step)
        for artist,a in zip(artists,(r,c,np.maximum(np.abs(c-r),errornorm.vmin))):artist.set_data(np.ma.masked_invalid(a))
        scale_note=" · cor: potência 1/4" if app=="hotspot3d" else ""
        fig.suptitle(f"{app} · {field} · passo {step} · t = {step*cm['dt']:.4g} s{scale_note}",fontsize=11)
        fig.canvas.draw();frame=Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[...,:3].copy())
        frames.append(frame.convert("P",palette=1,colors=128))  # ADAPTIVE, supported by older Pillow too
    frames[0].save(dest,save_all=True,append_images=frames[1:],duration=100,loop=0,optimize=True)
    plt.close(fig)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("campaign",type=Path);ap.add_argument("--output",type=Path,required=True)
    ap.add_argument("--gifs",action="store_true");ap.add_argument("--max-frames",type=int,default=32)
    ap.add_argument("--precisions",help="optional GIF selection; all records still analyzed")
    args=ap.parse_args();camp=args.campaign.resolve();out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    manifest=camp/"MANIFEST.sha256"
    if not manifest.exists():raise ValueError("campaign is incomplete: MANIFEST.sha256 missing")
    for line in manifest.read_text().splitlines():
        expected,rel=line.split("  ",1);path=(camp/rel).resolve()
        if not path.is_relative_to(camp):raise ValueError("invalid manifest path")
        h=hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
        if h.hexdigest()!=expected:raise ValueError("raw-data checksum mismatch: "+rel)
    meta=json.loads((camp/"campaign.json").read_text());app=meta["application"]
    rows=list(csv.DictReader((camp/"runs.csv").open()));records=[]
    chosen=set(args.precisions.split(",")) if args.precisions else None
    refcache={}
    for row in rows:
        d=camp/row["run_dir"];record=dict(row)
        if row["status"]!="ok":records.append(record);continue
        if row["size"] not in refcache:
            refdir=camp/"references"/row["size"]
            refcache[row["size"]]={f:read_state(refdir/("final_state_q.bin" if f=="q" else "final_state.bin"))
                                   for f in (("p","q") if app=="fletcher" and (refdir/"final_state_q.bin").exists() else ("temperature",) if app=="hotspot3d" else ("p",))}
        result=json.loads((d/"result.json").read_text());cfg=result["config"];record["contract"]=cfg["numerical_contract"]
        record["timing_comparable"]=cfg["timing_comparable"];record["timing"]=result["timing"]
        record["wall_process_s"]=result.get("wall_process_s")
        record["per_problem_setup_s"]=sum(float(result["timing"].get(k) or 0) for k in ("model_build_s","input_prep_s"))
        record["nvml"]=result.get("nvml",{})
        record["diagnostics"]=result.get("numerical_diagnostics")
        record["errors"]={}
        for field,ref in refcache[row["size"]].items():
            path=d/("final_state_q.bin" if field=="q" else "final_state.bin")
            if not path.exists():continue
            candidate=read_state(path);e=errors(ref,candidate);record["errors"][field]=e
            e["criterion_pass"]=(e["finite"] and e["max_abs_error"] is not None and
                (e["max_abs_error"]<=.001 if app=="hotspot3d" else e["max_abs_error_rel_reference_max"] is not None and e["max_abs_error_rel_reference_max"]<=.1))
            if args.gifs and (chosen is None or row["precision"] in chosen) and (d/("states_q" if field=="q" else "states")/"manifest.json").exists():
                render_gif(camp/"references"/row["size"],d,field,out/f"{d.name}_{field}.gif",row["precision"],app,args.max_frames)
        records.append(record)
    (out/"records.json").write_text(json.dumps(records,indent=2,allow_nan=False)+"\n")
    groups={}
    for r in records:
        if r["status"]=="ok" and r.get("timing_comparable"):
            groups.setdefault((r["precision"],r["size"],r["graph"]),[]).append(r)
    summary=[]
    rng=np.random.default_rng(20261109)
    for key,g in groups.items():
        times=np.array([r["timing"]["kernel_region_s"] for r in g]);total=np.array([r["timing"]["time_total_s"] for r in g])
        boot=np.median(rng.choice(times,size=(5000,len(times)),replace=True),axis=1) if len(times)>1 else None
        summary.append(dict(precision=key[0],size=int(key[1]),graph=key[2],n=len(g),kernel_median_s=float(np.median(times)),
                            kernel_min_s=float(times.min()),kernel_max_s=float(times.max()),kernel_sd_s=float(np.std(times,ddof=1)) if len(g)>1 else None,
                            median_bootstrap_p025_s=float(np.quantile(boot,.025)) if boot is not None else None,
                            median_bootstrap_p975_s=float(np.quantile(boot,.975)) if boot is not None else None,
                            total_median_s=float(np.median(total)),accuracy_checked_replicates=sum(bool(r.get("errors")) for r in g)))
        summary[-1]["contaminated_runs"]=sum(r.get("contaminated")=="True" for r in g)
        summary[-1]["unknown_contamination_runs"]=sum(r.get("contaminated", "unknown")=="unknown" for r in g)
        summary[-1]["setup_plus_instrumented_total_median_s"]=float(np.median([r["per_problem_setup_s"]+r["timing"]["time_total_s"] for r in g]))
        summary[-1]["process_wall_median_s"]=float(np.median([r["wall_process_s"] for r in g if r["wall_process_s"] is not None]))
    (out/"timing_summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    if summary:
        with (out/"timing_summary.csv").open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
    text=[f"# Implementação de precisão — {app}","",f"Campanha: `{camp.name}`. Fase: `{meta['phase']}`.",
          "Os erros comparam os estados gravados com a referência computacional FP64 da mesma campanha.",
          "", "| Estratégia | Malha | Réplica | Graph | Campo | L2 relativo | Erro máximo | Critério |", "|---|---:|---:|---|---|---:|---:|---|"]
    for r in records:
        for field,e in r.get("errors",{}).items():
            fmt=lambda x:"—" if x is None else f"{x:.6g}"
            text.append(f"| {r['precision']} | {r['size']} | {r['replicate']} | {r['graph']} | {field} | {fmt(e['relative_l2_error'])} | {fmt(e['max_abs_error'])} | {'atende' if e['criterion_pass'] else 'falha'} |")
    text += ["","Critério: HotSpot3D ≤ 0,001 K; Fletcher erro máximo / máximo absoluto FP64 ≤ 0,1, avaliado separadamente em p e q.",
             "Tempos de validação com diagnóstico e amostras não são usados para desempenho.",
             "Pilotos locais não substituem a campanha com controles de hardware e replicações da proposta.",""]
    (out/"report.md").write_text("\n".join(text))
    (out/"provenance.json").write_text(json.dumps({
        "generator":str(Path(__file__).resolve()),"generator_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "decoder_sha256":hashlib.sha256(Path(__file__).with_name("render_propagation.py").read_bytes()).hexdigest(),
        "raw_manifest_sha256":hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "numpy":np.__version__,"matplotlib":matplotlib.__version__,"Pillow":PIL.__version__,
        "raw_manifest_verified":True,"bootstrap_seed":20261109,"bootstrap_resamples":5000,
        "argv":sys.argv},indent=2)+"\n")
    (out/"analysis_source.py").write_bytes(Path(__file__).read_bytes())
    (out/"render_propagation.py").write_bytes(Path(__file__).with_name("render_propagation.py").read_bytes())
    with (out/"MANIFEST.sha256").open("w") as f:
        for p in sorted(out.iterdir()):
            if p.is_file() and p.name!="MANIFEST.sha256":f.write(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n")
    print(out)


if __name__=="__main__":main()
