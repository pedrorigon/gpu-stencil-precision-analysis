#!/usr/bin/env python3
"""Build auditable native Google Slides requests from the existing Etapa 2 data.

Does not access the network or mutate the deck. Charts are editable native shapes;
the four supplementary GIFs use recorded solver checkpoints, also used by the videos.
Usage: python3 analysis/etapa2_google_slides.py [build-directory]
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/tmp/etapa2-google-slides/build"
OUT.mkdir(parents=True, exist_ok=True)
TAB = ROOT / "results/etapa2/tables"
ASSETS = ROOT / "results/etapa2_slides"
M = dict(re.findall(r"\\newcommand\{\\Num(\w+)\}\{(.*)\}", (ROOT / "results/etapa2/numbers.tex").read_text()))

INK, MUTED, RED, BLUE, ORANGE, PURPLE, GREEN = "#212121", "#555555", "#800000", "#0A6F9C", "#C46C00", "#5E3C99", "#2E7D32"
GRID, GRAY, WHITE = "#E6E6E6", "#BBBBBB", "#FFFFFF"
COLORS = {"FP64 e emulações": RED, "32 bits": BLUE, "16 a 8 bits": ORANGE, "menos de 8 bits": PURPLE}
S = []
current = None


def read(name):
    return list(csv.DictReader((TAB / f"{name}.csv").open()))


def fnum(x, n=2):
    return f"{float(x):,.{n}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def sci(x, n=1):
    return f"{float(x):.{n}e}".replace(".", ",").replace("e-0", "e−").replace("e+0", "e+")


def rgb(c):
    return {k: int(c[i:i+2], 16) / 255 for k, i in zip(("red", "green", "blue"), (1, 3, 5))}


def props(x, y, w, h):
    return {"pageObjectId": current["id"], "size": {"width": {"magnitude": w, "unit": "PT"}, "height": {"magnitude": h, "unit": "PT"}},
            "transform": {"scaleX": 1, "scaleY": 1, "translateX": x, "translateY": y, "unit": "PT"}}


def req(kind, value):
    current["requests"].append({kind: value})


def oid(role):
    current["counter"] += 1
    return f"rpt_{current['id']}_{role}_{current['counter']:04d}"


def shape(x, y, w, h, fill, typ="RECTANGLE", alpha=1, outline=None):
    i = oid("mark")
    req("createShape", {"objectId": i, "shapeType": typ, "elementProperties": props(x, y, max(w, .02), max(h, .02))})
    p = {"shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}, "alpha": alpha}},
         "outline": {"propertyState": "NOT_RENDERED"}}
    if outline:
        p["outline"] = {"outlineFill": {"solidFill": {"color": {"rgbColor": rgb(outline)}, "alpha": 1}}, "weight": {"magnitude": .7, "unit": "PT"}, "propertyState": "RENDERED"}
    req("updateShapeProperties", {"objectId": i, "shapeProperties": p, "fields": "shapeBackgroundFill,outline"})
    return i


def text(x, y, w, h, t, size=16, color=INK, bold=False, align="START", font="Arial"):
    i = oid("text")
    req("createShape", {"objectId": i, "shapeType": "TEXT_BOX", "elementProperties": props(x, y, w, h)})
    req("insertText", {"objectId": i, "text": str(t), "insertionIndex": 0})
    req("updateTextStyle", {"objectId": i, "textRange": {"type": "ALL"},
        "style": {"fontFamily": font, "fontSize": {"magnitude": size, "unit": "PT"}, "bold": bold,
                  "foregroundColor": {"opaqueColor": {"rgbColor": rgb(color)}}},
        "fields": "fontFamily,fontSize,bold,foregroundColor"})
    req("updateParagraphStyle", {"objectId": i, "textRange": {"type": "ALL"},
        "style": {"alignment": align, "spaceAbove": {"magnitude": 0, "unit": "PT"}, "spaceBelow": {"magnitude": 0, "unit": "PT"}, "lineSpacing": 105},
        "fields": "alignment,spaceAbove,spaceBelow,lineSpacing"})
    req("updateShapeProperties", {"objectId": i, "shapeProperties": {"contentAlignment": "TOP", "autofit": {"autofitType": "NONE"}}, "fields": "contentAlignment,autofit.autofitType"})
    current["text_boxes"].append({"id": i, "x": x, "y": y, "w": w, "h": h, "text": str(t), "size": size})
    return i


def line(x1, y1, x2, y2, color=GRID, weight=.7, dash=False):
    if abs(x2-x1) < .01:
        return shape(x1, min(y1,y2), weight, abs(y2-y1), color)
    if abs(y2-y1) < .01 and not dash:
        return shape(min(x1,x2), y1, abs(x2-x1), weight, color)
    i = oid("line")
    dx, dy = x2-x1, y2-y1
    p = props(x1, y1, max(abs(dx), .01), max(abs(dy), .01))
    p["transform"].update(scaleX=1 if dx >= 0 else -1, scaleY=1 if dy >= 0 else -1)
    req("createLine", {"objectId": i, "category": "STRAIGHT", "elementProperties": p})
    lp = {"lineFill": {"solidFill": {"color": {"rgbColor": rgb(color)}, "alpha": 1}}, "weight": {"magnitude": weight, "unit": "PT"}, "dashStyle": "DASH" if dash else "SOLID"}
    req("updateLineProperties", {"objectId": i, "lineProperties": lp, "fields": "lineFill,weight,dashStyle"})
    return i


def dot(x, y, color, r=2.5, alpha=1, outline=None):
    return shape(x-r, y-r, 2*r, 2*r, color, "ELLIPSE", alpha, outline)


def image_asset(path, x, y, w, h=None, role="evidence"):
    from PIL import Image
    path = Path(path)
    im = Image.open(path)
    natural_h = w * im.height / im.width
    if h and natural_h > h:
        w = h * im.width / im.height
        natural_h = h
    i = oid("image")
    current["images"].append({"createImage": {"objectId": i, "url": str(path), "elementProperties": props(x, y, w, natural_h)}})
    current["media"].append({"id": i, "path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "width": im.width, "height": im.height, "frames": getattr(im, "n_frames", 1), "bytes": path.stat().st_size, "role": role})


def foot(t):
    text(27, 365, 650, 27, t, 10, MUTED)


def slide(n, title, subtitle, sources, notes=""):
    global current
    current = {"id": f"e2_20261109_{n:02d}", "title": title, "subtitle": subtitle, "requests": [], "images": [], "media": [], "text_boxes": [], "counter": 0,
               "sources": sources, "notes": notes, "role": "main" if n<=15 else "supplementary"}
    S.append(current)
    req("createSlide", {"objectId": current["id"], "slideLayoutReference": {"layoutId": "p20"}})
    # Inspected native Blank layout inherits the source deck's white background.
    text(26, 14, 658, 40, title, 25, RED, True)
    shape(27, 60, 666, 1.8, RED)
    if subtitle:
        text(27, 66, 656, 25, subtitle, 12, MUTED)
    text(670, 384, 25, 15, f"{n:02d}" if n<=15 else f"C{n-15}", 9, MUTED, align="END")


def flat_metric(x, y, w, big, caption, color=RED, size=34):
    text(x, y, w, 52, big, size, color, True)
    text(x, y+51, w, 47, caption, 14)


def table(x, y, widths, rows, row_h=30, size=14):
    i = oid("table")
    req("createTable", {"objectId": i, "rows": len(rows), "columns": len(widths), "elementProperties": {"pageObjectId": current["id"]}})
    req("updatePageElementTransform", {"objectId": i, "applyMode": "ABSOLUTE", "transform": {"scaleX": 1, "scaleY": 1, "translateX": x, "translateY": y, "unit": "PT"}})
    for c,w in enumerate(widths):
        req("updateTableColumnProperties", {"objectId": i, "columnIndices": [c], "tableColumnProperties": {"columnWidth": {"magnitude": w, "unit": "PT"}}, "fields": "columnWidth"})
    req("updateTableRowProperties", {"objectId": i, "tableRowProperties": {"minRowHeight": {"magnitude": row_h, "unit": "PT"}}, "fields": "minRowHeight"})
    req("updateTableCellProperties", {"objectId": i, "tableCellProperties": {"contentAlignment": "MIDDLE", "tableCellBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(WHITE)}, "alpha": 1}}}, "fields": "contentAlignment,tableCellBackgroundFill"})
    req("updateTableBorderProperties", {"objectId": i, "borderPosition": "ALL", "tableBorderProperties": {"tableBorderFill": {"solidFill": {"color": {"rgbColor": rgb(GRID)}, "alpha": 1}}, "weight": {"magnitude": .5, "unit": "PT"}}, "fields": "tableBorderFill,weight"})
    for r,row in enumerate(rows):
        for c,t in enumerate(row):
            loc={"rowIndex": r,"columnIndex":c}
            req("insertText", {"objectId": i, "cellLocation":loc, "text": str(t), "insertionIndex":0})
            req("updateTextStyle", {"objectId": i, "cellLocation":loc,"textRange":{"type":"ALL"}, "style":{"fontFamily":"Arial","fontSize":{"magnitude":size,"unit":"PT"},"bold":r==0,"foregroundColor":{"opaqueColor":{"rgbColor":rgb(RED if r==0 else INK)}}},"fields":"fontFamily,fontSize,bold,foregroundColor"})
            req("updateParagraphStyle", {"objectId":i,"cellLocation":loc,"textRange":{"type":"ALL"},"style":{"spaceAbove":{"magnitude":0,"unit":"PT"},"spaceBelow":{"magnitude":0,"unit":"PT"},"lineSpacing":100},"fields":"spaceAbove,spaceBelow,lineSpacing"})
    return i


def linear_axes(x,y,w,h,xlim,ylim,xticks,yticks,xlabel="",ylabel=""):
    xf=lambda v:x+(v-xlim[0])/(xlim[1]-xlim[0])*w
    yf=lambda v:y+h-(v-ylim[0])/(ylim[1]-ylim[0])*h
    for v,l in yticks:
        line(x,yf(v),x+w,yf(v)); text(x-38,yf(v)-9,33,18,l,10,MUTED,align="END")
    for v,l in xticks:
        text(xf(v)-23,y+h+2,46,18,l,10,MUTED,align="CENTER")
    line(x,y+h,x+w,y+h,GRAY)
    if xlabel:text(x,y+h+22,w,22,xlabel,11,MUTED,align="CENTER")
    if ylabel:text(x,y-24,w,22,ylabel,11,MUTED)
    return xf,yf
