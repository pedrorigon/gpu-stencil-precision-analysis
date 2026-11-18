#!/usr/bin/env python3
"""GIFs de comparação entre estratégias para os slides (Fase 2): a execução real e a variação em relação ao FP64.

Lê só as amostras gravadas pelo solver (run_propagation.py), as mesmas dos vídeos de render_propagation.py. Cada GIF é uma
montagem sincronizada do plano xz que passa pela fonte: na linha de cima, o campo p; na de baixo, |p - p_FP64|. As escalas de
cor são as mesmas em todos os painéis e em todos os GIFs, de modo que a mesma cor é o mesmo valor. A paleta indexada é fixa e
sem pontilhado, para o arquivo ficar leve. Nomes e legendas ficam no slide, como texto; no GIF fica só o tempo, que muda a cada
quadro. Grava também color_scales.png, com as duas escalas de cor, e groups.json, com a posição de cada painel.

Uso: analysis/render_comparison_gifs.py <campanha> <saída> [--stride 2] [--panel 216] [--levels 41] [--fps 12]
"""
import argparse
import json
import os
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

GROUPS = {  # arquivo: (faixa, [(identificador, nome), ...])
    "comparison_64_32_bits": ("64 e 32 bits", [("fp64", "FP64 (referência)"), ("dw32", "FP64 + Emu (2×FP32)"), ("fp32", "FP32"), ("q32", "Q32")]),
    "comparison_16_bits": ("16 bits", [("fp16s", "FP16 + Arm"), ("fp16ssr", "FP16 + Arm + SR"), ("bf16s", "BF16 + Arm"), ("bf16", "BF16")]),
    "comparison_8_bits": ("8 bits", [("fp8e4m3s", "E4M3 + Arm"), ("fp8e5m2s", "E5M2 + Arm"), ("fp8e4m3z", "E4M3 + Esc"), ("q8", "Q8")]),
    "comparison_under_8_bits": ("Menos de 8 bits", [("fp7e3m3z", "E3M3 + Esc"), ("fp5e2m2z", "E2M2 + Esc"), ("fp4e2m1z", "E2M1 + Esc"), ("q6sr", "Q6 + SR")]),
}
# Paleta do template: branco de fundo, texto escuro; campo azul e vermelho, com o centro claro; diferença do preto ao amarelo.
BG, INK, MUTED = (255, 255, 255), (33, 33, 33), (92, 92, 92)
VALUE_STOPS = [(0.0, (8, 48, 107)), (0.25, (10, 111, 156)), (0.46, (214, 232, 240)), (0.5, (250, 250, 250)), (0.54, (245, 220, 212)), (0.75, (196, 60, 40)), (1.0, (102, 0, 0))]
DIFF_STOPS = [(0.0, (0, 0, 4)), (0.25, (60, 15, 110)), (0.5, (140, 41, 129)), (0.7, (222, 73, 104)), (0.85, (254, 159, 109)), (1.0, (252, 253, 191))]
DIFF_LOG_MIN, DIFF_LOG_MAX = -14.0, 1.0
FONT_DIRECTORY = Path(os.environ.get("STENCIL_GIF_FONT_DIR", "/usr/share/fonts/truetype/liberation2"))
FONT_REG = FONT_DIRECTORY / "LiberationSans-Regular.ttf"
FONT_BOLD = FONT_DIRECTORY / "LiberationSans-Bold.ttf"


def ramp(stops, n):
    xs = np.array([s[0] for s in stops])
    cols = np.array([s[1] for s in stops], dtype=float)
    t = np.linspace(0, 1, n)
    return np.stack([np.interp(t, xs, cols[:, k]) for k in range(3)], axis=1).round().astype(np.uint8)


def minifloat_table(e_bits, m_bits, specials):
    size = 1 << (1 + e_bits + m_bits)
    code = np.arange(size, dtype=np.int64)
    sign = np.where(code >> (e_bits + m_bits) & 1, -1.0, 1.0)
    exponent = (code >> m_bits) & ((1 << e_bits) - 1)
    mantissa = code & ((1 << m_bits) - 1)
    bias = (1 << (e_bits - 1)) - 1
    value = np.where(exponent == 0, mantissa * 2.0 ** (1 - bias - m_bits), (1.0 + mantissa / float(1 << m_bits)) * np.power(2.0, exponent.astype(np.float64) - bias))
    full = exponent == (1 << e_bits) - 1
    value = np.where(full, np.where(mantissa == 0, np.inf, np.nan), value) if specials == "ieee" else np.where(full & (mantissa == (1 << m_bits) - 1), np.nan, value)
    return sign * value


NATIVE = {"f16": (np.uint16, minifloat_table(5, 10, "ieee")), "bf16": (np.uint16, minifloat_table(8, 7, "ieee")),
          "e4m3": (np.uint8, minifloat_table(4, 3, "fn")), "e5m2": (np.uint8, minifloat_table(5, 2, "ieee"))}


def read_values(path, dtype, count, offset_items):
    """Lê só o trecho do plano: os arquivos têm dezenas de MB, e só um plano entra no GIF."""
    if dtype in ("f32", "f64"):
        return np.fromfile(path, dtype=np.float32 if dtype == "f32" else np.float64, count=count, offset=offset_items * (4 if dtype == "f32" else 8))
    raw, table = NATIVE[dtype]
    return table[np.fromfile(path, dtype=raw, count=count, offset=offset_items * np.dtype(raw).itemsize)]


class Plane:
    def __init__(self, campaign, pid):
        self.dir = os.path.join(campaign, pid, "states")
        with open(os.path.join(self.dir, "manifest.json")) as f:
            self.m = json.load(f)

    def xz(self, step):
        m = self.m
        a = read_values(os.path.join(self.dir, f"step_{step:08d}.bin"), m["dtype"], m["nx"] * m["nz"], m["nx"] * m["ny"])
        return a.reshape(m["nz"], m["nx"]).astype(np.float64)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign")
    ap.add_argument("out")
    ap.add_argument("--stride", type=int, default=2, help="usa uma a cada N amostras gravadas")
    ap.add_argument("--panel", type=int, default=216, help="lado de cada painel, em pixels")
    ap.add_argument("--levels", type=int, default=41, help="níveis de cor de cada escala; ímpar, para p = 0 ficar no centro neutro")
    ap.add_argument("--fps", type=int, default=12)
    ap.add_argument("--only", choices=GROUPS, help="um dos GIFs, para testes")
    args = ap.parse_args()
    if args.stride < 1 or args.panel < 2 or not 3 <= args.levels <= 125 or args.levels % 2 == 0 or not 1 <= args.fps <= 100:
        ap.error("stride >= 1, panel >= 2, levels ímpar entre 3 e 125 e fps entre 1 e 100")
    os.makedirs(args.out, exist_ok=True)

    with open(os.path.join(os.path.dirname(args.campaign.rstrip("/")), "..", "..", "results", os.path.basename(args.campaign.rstrip("/")), "videos_manifest.json")) as f:
        scale = json.load(f)["value_scale"]
    vmax, linear = float(scale["vmax"]), float(scale["linear"])
    if not np.isfinite([vmax, linear]).all() or min(vmax, linear) <= 0:
        ap.error("a escala de referência exige vmax e linear positivos e finitos")
    norm = np.arcsinh(vmax / linear)

    n_ui = 4
    val = ramp(VALUE_STOPS, args.levels)
    dif = ramp(DIFF_STOPS, args.levels)
    palette = np.zeros((256, 3), dtype=np.uint8)
    palette[0], palette[1], palette[2], palette[3] = BG, INK, MUTED, (255, 0, 255)  # magenta: valor não finito
    palette[n_ui:n_ui + args.levels] = val
    palette[n_ui + args.levels:n_ui + 2 * args.levels] = dif

    font_t = ImageFont.truetype(FONT_BOLD, 15)
    gap, panel, time_row = 8, args.panel, 24
    width = 4 * panel + 3 * gap
    height = 2 * panel + gap + time_row

    def base(t_label):
        im = Image.new("P", (width, height), 0)
        im.putpalette(palette.flatten().tolist())
        ImageDraw.Draw(im).text((0, height - time_row + 4), t_label, font=font_t, fill=1)
        return im

    ref = Plane(args.campaign, "fp64")
    if not ref.m["steps"]:
        ap.error("a referência não contém checkpoints")
    steps = ref.m["steps"][args.stride - 1::args.stride]
    if ref.m["steps"][-1] not in steps:
        steps.append(ref.m["steps"][-1])
    dt = ref.m["dt"]
    for stem, (band, members) in GROUPS.items():
        if args.only and stem != args.only:
            continue
        planes = [Plane(args.campaign, pid) for pid, _ in members]
        for plane in planes:
            keys = ("field", "nx", "ny", "nz", "source_x", "source_y", "source_z", "dx", "dy", "dz", "dt", "steps")
            if any(plane.m.get(k) != ref.m.get(k) for k in keys):
                ap.error(f"a amostragem de {plane.dir} difere da referência FP64")
        names = [name for _, name in members]
        frames = []
        for step in steps:
            r = ref.xz(step)
            im = base(f"t = {step * dt:.3f} s".replace(".", ","))
            a = np.array(im)
            for k, plane in enumerate(planes):
                v = plane.xz(step)
                x0 = k * (panel + gap)
                bad = ~np.isfinite(v)
                u = np.clip(0.5 + 0.5 * np.arcsinh(np.nan_to_num(v, nan=0.0, posinf=vmax, neginf=-vmax) / linear) / norm, 0, 1)
                iv = n_ui + np.minimum((u * args.levels).astype(int), args.levels - 1)
                iv[bad] = 3
                with np.errstate(divide="ignore", invalid="ignore"):
                    ld = (np.log10(np.abs(np.nan_to_num(v - r, nan=np.inf, posinf=1e30, neginf=1e30))) - DIFF_LOG_MIN) / (DIFF_LOG_MAX - DIFF_LOG_MIN)
                id_ = n_ui + args.levels + np.minimum((np.clip(ld, 0, 1) * args.levels).astype(int), args.levels - 1)
                id_[bad | ~np.isfinite(r)] = 3
                # Mesma amostragem nas duas linhas: vizinho mais próximo, sem criar cores que não existem na paleta.
                sy = np.linspace(0, v.shape[0] - 1, panel).astype(int)
                sx = np.linspace(0, v.shape[1] - 1, panel).astype(int)
                a[0:panel, x0:x0 + panel] = iv[np.ix_(sy, sx)]
                a[panel + gap:2 * panel + gap, x0:x0 + panel] = id_[np.ix_(sy, sx)]
                for y0 in (0, panel + gap):  # moldura fina: o centro do campo é quase branco, como o slide
                    a[y0, x0:x0 + panel] = a[y0 + panel - 1, x0:x0 + panel] = 2
                    a[y0:y0 + panel, x0] = a[y0:y0 + panel, x0 + panel - 1] = 2
            f = Image.fromarray(a, "P")
            f.putpalette(palette.flatten().tolist())
            frames.append(f)
        out = os.path.join(args.out, stem + ".gif")
        durations = [int(1000 / args.fps)] * (len(frames) - 1) + [1800]
        frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=False, disposal=1)
        frames[-1].convert("RGB").save(os.path.join(args.out, stem + "_final.png"))
        print(f"{stem}: {len(frames)} quadros, {width}x{height}, {os.path.getsize(out) / 2**20:.1f} MiB")
    # Escalas de cor com rótulos, para o slide: horizontais, na mesma paleta dos GIFs.
    font_l = ImageFont.truetype(FONT_REG, 26)
    font_b = ImageFont.truetype(FONT_BOLD, 26)
    w, h = 1500, 230
    bar = Image.new("RGB", (w, h), BG)
    d = ImageDraw.Draw(bar)

    def draw_scale(x0, x1, colors, title, ticks):
        d.text((x0, 6), title, font=font_b, fill=INK)
        n = len(colors)
        for k in range(n):
            d.rectangle([x0 + (x1 - x0) * k / n, 50, x0 + (x1 - x0) * (k + 1) / n, 104], fill=tuple(int(c) for c in colors[k]))
        d.rectangle([x0, 50, x1, 104], outline=MUTED, width=2)
        for u, label in ticks:
            x = x0 + (x1 - x0) * u
            d.line([x, 104, x, 118], fill=INK, width=2)
            tw = d.textlength(label, font=font_l)
            d.text((min(max(x - tw / 2, x0), x1 - tw), 124), label, font=font_l, fill=INK)

    value_ticks = [(0.5 + 0.5 * np.arcsinh(v / linear) / norm, f"{v:.0e}".replace("e-0", "e-").replace("e+00", "") if v else "0") for v in (-0.3, -0.01, 0.0, 0.01, 0.3)]
    draw_scale(20, 700, val, "Pressão da onda p (unidades do solver)", value_ticks)
    diff_ticks = [((e - DIFF_LOG_MIN) / (DIFF_LOG_MAX - DIFF_LOG_MIN), f"1e{e}") for e in (-14, -11, -8, -5, -2, 1)]
    draw_scale(800, 1480, dif, "Diferença absoluta para o FP64, |p − p(FP64)|", diff_ticks)
    bar = bar.crop((0, 0, w, 170))
    bar.save(os.path.join(args.out, "color_scales.png"))
    with open(os.path.join(args.out, "groups.json"), "w", encoding="utf-8") as f:
        json.dump({"panel": panel, "gap": gap, "time_row": time_row, "width": width, "height": height,
                   "groups": {k: {"band": b, "names": [n for _, n in m], "ids": [i for i, _ in m]} for k, (b, m) in GROUPS.items()}}, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
