#!/usr/bin/env python3
"""Página local com os vídeos, as figuras e o catálogo das estratégias (DEC-029) — Fase 2.

Lê o que analysis/render_propagation.py e os scripts em R gravaram em <saída> e monta <saída>/gallery.html, com caminhos
relativos: basta abrir o arquivo num navegador. Não calcula nada novo. Uso: analysis/propagation_gallery.py <saída> [--catalog docs/07-....md]
"""
import argparse
import csv
import glob
import html
import json
import os
import sys


def table_from_markdown(lines):
    rows = [ln.strip().strip("|").split(" | ") for ln in lines if ln.startswith("|")]
    head, body = rows[0], rows[2:]
    def cell(c):
        c = html.escape(c.strip())
        parts = c.split("`")
        return "".join(f"<code>{p}</code>" if i % 2 else p for i, p in enumerate(parts))
    out = ['<div class="wrap catalog"><table><thead><tr>'] + [f"<th>{cell(c)}</th>" for c in head] + ["</tr></thead><tbody>"]
    for r in body:
        out += ["<tr>"] + [f"<td>{cell(c)}</td>" for c in r] + ["</tr>"]
    out.append("</tbody></table></div>")
    return "".join(out)


def catalog_sections(path):
    if not path or not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    out, block = [], []
    def flush():
        nonlocal block
        if block:
            out.append(table_from_markdown(block))
            block = []
    for ln in lines:
        if ln.startswith("|"):
            block.append(ln)
            continue
        flush()
        if ln.startswith("## "):
            out.append(f"<h3>{html.escape(ln[3:])}</h3>")
        elif ln.startswith("- "):
            out.append(f"<p class='item'>{html.escape(ln[2:])}</p>")
    flush()
    return "".join(out)


PAGE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Propagação por precisão</title>
<style>
:root{--bg:#0b0e14;--panel:#141923;--text:#e6e6e6;--muted:#9aa3b2;--line:#2a3140;--accent:#ffb454}
@media (prefers-color-scheme: light){:root:not([data-theme="dark"]){--bg:#f7f7f5;--panel:#fff;--text:#1a1c20;--muted:#5d6470;--line:#d9dbe0;--accent:#b5651d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,sans-serif}
main{max-width:1320px;margin:0 auto;padding:20px 16px 60px}h1{font-size:24px;margin:0 0 4px}h2{font-size:19px;margin:34px 0 10px;border-top:1px solid var(--line);padding-top:18px}
h3{font-size:16px;margin:22px 0 8px}p{margin:6px 0;color:var(--muted)}p.item{margin:3px 0}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:12px 0}select,button{background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:7px 10px;font:inherit}
button{cursor:pointer}.videos{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr));gap:12px}.videos figure{margin:0}
video,img{width:100%;height:auto;display:block;border-radius:6px;background:#000}img{background:#fff}figcaption{color:var(--muted);font-size:13px;margin:4px 0 0}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid var(--line);padding:5px 8px;text-align:left;white-space:nowrap}
th{color:var(--muted);font-weight:600;position:sticky;top:0;background:var(--bg)}th.n{text-align:right}td.n{text-align:right;font-variant-numeric:tabular-nums}code{font-size:12.5px}
tr.pick{cursor:pointer}tr.pick:hover{background:var(--panel)}tr.on{background:var(--panel);outline:1px solid var(--accent)}
.catalog td{white-space:normal}.catalog code{white-space:nowrap}.figs{display:grid;gap:18px}.note{border-left:3px solid var(--accent);padding:6px 12px;background:var(--panel);border-radius:0 6px 6px 0}
</style></head><body><main>
<h1>Propagação da onda por precisão</h1>
<p>__SUBTITLE__</p>
<p class="note">Dados medidos em GPU real e ainda não validados. As cores têm a mesma escala em todos os vídeos: a mesma cor é o mesmo valor em qualquer estratégia. Magenta marca valores não finitos.</p>
<h2>Vídeos</h2>
<div class="bar"><label for="s">Estratégia</label><select id="s"></select><button id="prev">Anterior</button><button id="next">Próxima</button><button id="sync">Reiniciar os dois</button></div>
<div class="videos"><figure><video id="v" controls loop muted playsinline></video><figcaption>Valores do campo p, em 3D e nos planos 2D</figcaption></figure>
<figure><video id="d" controls loop muted playsinline></video><figcaption>Diferença para a referência FP64, em escala logarítmica</figcaption></figure></div>
<h3>Erro no instante final, por estratégia</h3><p>Clique em uma linha para abrir os vídeos dela. Erros no volume amostrado.</p>
<div class="wrap"><table id="t"><thead><tr><th>Estratégia</th><th>Armazena</th><th>Calcula</th><th>Modelo</th><th class="n">Erro L2 relativo</th><th class="n">Máx |Δ|</th><th class="n">Máx |p|</th><th class="n">Não finitos</th></tr></thead><tbody></tbody></table></div>
<h2>Figuras</h2><div class="figs">__FIGURES__</div>
<h2>Catálogo de estratégias e métricas</h2>__CATALOG__
</main><script>
const D=__DATA__;const s=document.getElementById('s'),v=document.getElementById('v'),d=document.getElementById('d'),tb=document.querySelector('#t tbody');
const fmt=x=>x===null||Number.isNaN(x)?'—':(x===0?'0':x.toExponential(2));
D.forEach((r,i)=>{const o=document.createElement('option');o.value=i;o.textContent=r.id;s.append(o);
 const tr=document.createElement('tr');tr.className='pick';tr.dataset.i=i;tr.innerHTML=`<td><code>${r.id}</code></td><td>${r.storage}</td><td>${r.compute}</td><td>${r.model}</td><td class=n>${fmt(r.l2)}</td><td class=n>${fmt(r.max)}</td><td class=n>${fmt(r.cmax)}</td><td class=n>${r.nonfinite}</td>`;tr.onclick=()=>pick(i,true);tb.append(tr);});
function pick(i,scroll){s.value=i;const r=D[i];v.src=r.values;d.src=r.difference;v.play().catch(()=>{});d.play().catch(()=>{});
 [...tb.children].forEach(t=>t.classList.toggle('on',+t.dataset.i===+i));if(scroll)s.scrollIntoView({behavior:'smooth',block:'start'});
 try{localStorage.setItem('picked',r.id)}catch(e){}}
s.onchange=()=>pick(+s.value);document.getElementById('prev').onclick=()=>pick((+s.value-1+D.length)%D.length);document.getElementById('next').onclick=()=>pick((+s.value+1)%D.length);
document.getElementById('sync').onclick=()=>{v.currentTime=0;d.currentTime=0;v.play().catch(()=>{});d.play().catch(()=>{})};
let start=0;try{const p=localStorage.getItem('picked');const k=D.findIndex(r=>r.id===p);if(k>=0)start=k}catch(e){}pick(start);
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("output")
    ap.add_argument("--catalog", default="docs/07-catalogo-estrategias-metricas.md")
    ap.add_argument("--campaign", required=True)
    ap.add_argument("--extra-figures", action="append", default=[], help="padrão de arquivos PNG de outras campanhas (glob)")
    args = ap.parse_args()
    with open(os.path.join(args.output, "videos_manifest.json")) as f:
        man = json.load(f)
    with open(os.path.join(args.campaign, "runs.csv")) as f:
        runs = {r["precision"]: r for r in csv.DictReader(f)}
    last = {}
    with open(os.path.join(args.output, "tables", "propagation_error_by_step.csv")) as f:
        for r in csv.DictReader(f):
            last[r["precision"]] = r  # o arquivo está em ordem de passo
    num = lambda x: None if x in ("", "nan") else float(x)  # noqa: E731
    order = sorted(man["precisions"], key=lambda p: (0 if p == man["reference"] else 1, num(last[p]["relative_l2_error"]) if num(last[p]["relative_l2_error"]) is not None else 1e300))
    data = []
    for p in order:
        stem = f"videos/fletcher_{man['workload']}_{p}"
        data.append({"id": p, "values": f"{stem}_values.mp4", "difference": f"{stem}_difference.mp4",
                     "storage": runs[p]["precision_storage"], "compute": runs[p]["precision_compute"], "model": runs[p]["precision_model"],
                     "l2": num(last[p]["relative_l2_error"]), "max": num(last[p]["max_abs_error"]), "cmax": num(last[p]["candidate_max_abs"]),
                     "nonfinite": int(last[p]["nonfinite"])})
    figs = []
    patterns = [os.path.join(args.output, "figures", "*.png")] + args.extra_figures
    for pattern in patterns:
        for png in sorted(glob.glob(pattern)):
            rel = os.path.relpath(png, args.output)
            name = os.path.splitext(os.path.basename(png))[0].replace("_", " ")
            figs.append(f'<figure><img loading="lazy" src="{html.escape(rel)}" alt="{html.escape(name)}"><figcaption>{html.escape(name)}</figcaption></figure>')
    page = (PAGE.replace("__SUBTITLE__", html.escape(f"Fletcher TTI, {man['workload']}, {len(order)} estratégias. Campanha {man['campaign']}."))
            .replace("__DATA__", json.dumps(data)).replace("__FIGURES__", "".join(figs)).replace("__CATALOG__", catalog_sections(args.catalog)))
    out = os.path.join(args.output, "gallery.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"-> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
