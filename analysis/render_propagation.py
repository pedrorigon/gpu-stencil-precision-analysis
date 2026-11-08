#!/usr/bin/env python3
"""Vídeos da propagação por estratégia (DEC-029) — Fase 2: lê só as amostras gravadas pelo solver (run_propagation.py).

Para cada estratégia, dois vídeos com o mesmo quadro:
  <id>_values.mp4       campo p: volume 3D (à esquerda) e planos xy, xz e yz pelo ponto da fonte;
  <id>_difference.mp4   |p - p_FP64|: as mesmas vistas, em escala logarítmica.
As escalas de cor são as mesmas em todos os vídeos: a mesma cor é o mesmo valor em qualquer estratégia. A escala dos
valores vem da referência FP64 da própria campanha. Pontos não finitos aparecem em magenta e são contados no quadro.

Grava também error_by_step.csv (erros no volume amostrado, por passo) e o manifesto com os hashes das amostras usadas.

Uso: analysis/render_propagation.py <campanha> <saída> [--precisions a,b,c] [--workers N] [--fps 20]
"""
import argparse
import csv
import json
import os
import subprocess
import sys
from multiprocessing import Pool

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import colormaps  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, Normalize  # noqa: E402
from matplotlib.cm import ScalarMappable  # noqa: E402

WIDTH, HEIGHT = 1280, 720
BG = "#0b0e14"
BACKGROUND = np.array([0x0b, 0x0e, 0x14], dtype=np.float64) / 255.0
FG = "#e6e6e6"
MUTED = "#8a93a3"
NONFINITE_RGB = np.array([1.0, 0.0, 1.0], dtype=np.float32)
# Divergente com o centro no fundo: p = 0 some, e a luminosidade cresce com |p| nos dois sinais.
VALUE_CMAP = LinearSegmentedColormap.from_list(
    "wave", [(0.0, "#a8e6ff"), (0.22, "#2f8fe0"), (0.42, "#123a6b"), (0.5, BG), (0.58, "#6b1d12"), (0.78, "#e8532b"), (1.0, "#ffdf9e")], N=512)
DIFF_CMAP = colormaps["inferno"]
DIFF_LOG_MIN, DIFF_LOG_MAX = -14.0, 1.0  # log10 |diferença|, igual em todos os vídeos
RENDER_SIZE = 200    # lado da imagem do volume antes de ampliar
SLABS = 48           # fatias de profundidade na composição
CAMERA_ELEV = np.deg2rad(22.0)
CAMERA_START = np.deg2rad(35.0)
CAMERA_TURN = np.deg2rad(70.0)  # giro total ao longo do vídeo


def minifloat_table(e_bits, m_bits, specials):
    """Valor de cada código de um formato (E, M), como em src/common/lowbit_float.hpp. specials: "ieee" (expoente todo em 1
    é infinito ou NaN) ou "fn" (só S.1...1.1...1 é NaN, como no E4M3)."""
    size = 1 << (1 + e_bits + m_bits)
    code = np.arange(size, dtype=np.int64)
    sign = np.where(code >> (e_bits + m_bits) & 1, -1.0, 1.0)
    exponent = (code >> m_bits) & ((1 << e_bits) - 1)
    mantissa = code & ((1 << m_bits) - 1)
    bias = (1 << (e_bits - 1)) - 1
    value = np.where(exponent == 0, mantissa * 2.0 ** (1 - bias - m_bits),
                     (1.0 + mantissa / float(1 << m_bits)) * np.power(2.0, exponent.astype(np.float64) - bias))
    full = exponent == (1 << e_bits) - 1
    if specials == "ieee":
        value = np.where(full, np.where(mantissa == 0, np.inf, np.nan), value)
    else:
        value = np.where(full & (mantissa == (1 << m_bits) - 1), np.nan, value)
    return sign * value


NATIVE_FORMATS = {"f16": (np.uint16, minifloat_table(5, 10, "ieee")), "bf16": (np.uint16, minifloat_table(8, 7, "ieee")),
                  "e4m3": (np.uint8, minifloat_table(4, 3, "fn")), "e5m2": (np.uint8, minifloat_table(5, 2, "ieee"))}


def read_values(path, dtype):
    """Valores de um arquivo de amostra, decodificados: FP32 e FP64 diretos, e os formatos nativos do campo pela tabela."""
    if dtype == "f32":
        return np.fromfile(path, dtype=np.float32)
    if dtype == "f64":
        return np.fromfile(path, dtype=np.float64)
    raw, table = NATIVE_FORMATS[dtype]
    return table[np.fromfile(path, dtype=raw)]


class Samples:
    """Amostras de uma estratégia, lidas conforme states/manifest.json."""

    def __init__(self, directory):
        self.dir = directory
        with open(os.path.join(directory, "states", "manifest.json")) as f:
            self.m = json.load(f)
        self.dtype = self.m["dtype"]
        self.steps = self.m["steps"]

    def read(self, step):
        m = self.m
        a = read_values(os.path.join(self.dir, "states", f"step_{step:08d}.bin"), self.dtype)
        nx, ny, nz, mx, my, mz = m["nx"], m["ny"], m["nz"], m["mx"], m["my"], m["mz"]
        i0, i1, i2 = nx * ny, nx * ny + nx * nz, nx * ny + nx * nz + ny * nz
        if a.size != i2 + mx * my * mz:
            raise SystemExit(f"tamanho inesperado em {self.dir} passo {step}")
        return {"xy": a[:i0].reshape(ny, nx), "xz": a[i0:i1].reshape(nz, nx), "yz": a[i1:i2].reshape(nz, ny),
                "vol": a[i2:].reshape(mz, my, mx)}


class Scales:
    """Mapeamentos de valor para [0, 1], fixos para a campanha inteira."""

    def __init__(self, vmax, linear):
        self.vmax, self.linear = float(vmax), float(linear)
        self.norm = np.arcsinh(self.vmax / self.linear)

    def value(self, v):
        return np.clip(0.5 + 0.5 * np.arcsinh(v / self.linear) / self.norm, 0.0, 1.0)

    def value_inverse(self, u):
        return self.linear * np.sinh((2.0 * u - 1.0) * self.norm)

    @staticmethod
    def difference(d):
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.clip((np.log10(np.abs(d)) - DIFF_LOG_MIN) / (DIFF_LOG_MAX - DIFF_LOG_MIN), 0.0, 1.0)


def reference_scales(ref):
    """Escala dos valores a partir da referência: máximo depois do fim do pulso da fonte, e trecho linear pelo campo no
    último quadro (a frente de onda decai com a distância e precisa continuar visível)."""
    late = ref.steps[len(ref.steps) // 4:]
    vmax = max(float(np.abs(ref.read(s)["vol"]).max()) for s in late[::8])
    last = np.abs(ref.read(ref.steps[-1])["vol"])
    linear = float(np.percentile(last[last > 0], 99.0)) * 0.05
    return Scales(vmax, linear)


class VolumeRenderer:
    """Composição volumétrica em software (emissão e absorção): projeta os voxels visíveis e compõe por fatias de
    profundidade, de trás para a frente. Só com numpy; a câmera gira devagar para dar a noção de profundidade."""

    def __init__(self, shape, size=RENDER_SIZE, slabs=SLABS):
        self.size, self.slabs = size, slabs
        mz, my, mx = shape
        scale = 2.0 / (max(shape) * np.sqrt(3.0))
        z, y, x = np.meshgrid(np.arange(mz, dtype=np.float32), np.arange(my, dtype=np.float32),
                              np.arange(mx, dtype=np.float32), indexing="ij")
        self.p = np.stack([(x - (mx - 1) / 2) * scale, (y - (my - 1) / 2) * scale, (z - (mz - 1) / 2) * scale], axis=0).reshape(3, -1)
        # Deslocamento fixo de cada voxel, menor que o espaçamento, só na projeção: evita o padrão de moiré da grade regular.
        jitter = np.random.default_rng(1).uniform(-0.4 * scale, 0.4 * scale, self.p.shape).astype(np.float32)
        self.q0 = self.p + jitter
        self.half = np.array([(mx - 1) / 2, (my - 1) / 2, (mz - 1) / 2], dtype=np.float32) * scale
        # Um octante removido, do lado da câmera: as faces do corte mostram o interior da casca.
        self.keep = ~((self.p[0] < 0) & (self.p[1] < 0) & (self.p[2] > 0))

    @staticmethod
    def rotation(azimuth):
        ca, sa, ce, se = np.cos(azimuth), np.sin(azimuth), np.cos(CAMERA_ELEV), np.sin(CAMERA_ELEV)
        rz = np.array([[ca, -sa, 0], [sa, ca, 0], [0, 0, 1]], dtype=np.float32)
        rx = np.array([[1, 0, 0], [0, se, ce], [0, -ce, se]], dtype=np.float32)
        return rx @ rz

    def render(self, rgb, alpha, mask, azimuth):
        """rgb (n, 3) e alpha (n) dos voxels em `mask`; devolve uma imagem RGB em [0, 1]."""
        r = self.rotation(azimuth)
        q = r @ self.q0[:, mask]
        size, slabs = self.size, self.slabs
        px = np.clip(((q[0] + 1.0) * 0.5 * size).astype(np.int32), 0, size - 1)
        py = np.clip(((1.0 - q[1]) * 0.5 * size).astype(np.int32), 0, size - 1)
        sl = np.clip(((q[2] + 1.0) * 0.5 * slabs).astype(np.int32), 0, slabs - 1)  # 0 = fundo
        index = (sl * size + py) * size + px
        n = slabs * size * size
        sum_a = np.bincount(index, weights=alpha, minlength=n).reshape(slabs, size, size)
        channels = [np.bincount(index, weights=alpha * rgb[:, k], minlength=n).reshape(slabs, size, size) for k in range(3)]
        image = np.empty((size, size, 3), dtype=np.float64)
        image[:, :] = BACKGROUND
        for s in range(slabs):
            a = 1.0 - np.exp(-sum_a[s])  # voxels somados na mesma célula: atenuação acumulada
            with np.errstate(invalid="ignore", divide="ignore"):
                w = np.where(sum_a[s] > 0, a / sum_a[s], 0.0)
            for k in range(3):
                image[:, :, k] = image[:, :, k] * (1.0 - a) + channels[k][s] * w
        return np.clip(image, 0.0, 1.0)

    def box_edges(self, azimuth):
        """Arestas da caixa do domínio, em coordenadas da imagem."""
        r = self.rotation(azimuth)
        hx, hy, hz = self.half
        c = np.array([[sx * hx, sy * hy, sz * hz] for sz in (-1, 1) for sy in (-1, 1) for sx in (-1, 1)], dtype=np.float32).T
        q = r @ c
        xs = (q[0] + 1.0) * 0.5 * self.size
        ys = (1.0 - q[1]) * 0.5 * self.size
        pairs = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7), (0, 4), (1, 5), (2, 6), (3, 7)]
        return [([xs[a], xs[b]], [ys[a], ys[b]]) for a, b in pairs]


def rgb_of(u, cmap):
    return cmap(u)[..., :3]


def colorize_plane(u, cmap, bad):
    out = rgb_of(np.nan_to_num(u), cmap)
    if bad.any():
        out[bad] = NONFINITE_RGB
    return out


class Frame:
    """Figura com o volume, os três planos e a curva de erro; atualizada a cada quadro."""

    def __init__(self, title, subtitle, kind, scales, meta, renderer, error_curve, steps):
        self.kind, self.scales, self.renderer = kind, scales, renderer
        self.steps = steps
        dpi = 100
        self.fig = plt.figure(figsize=(WIDTH / dpi, HEIGHT / dpi), dpi=dpi, facecolor=BG)
        plt.rcParams["font.family"] = "DejaVu Sans"
        self.fig.text(0.015, 0.955, title, color=FG, fontsize=17, fontweight="bold", va="center")
        self.fig.text(0.015, 0.905, subtitle, color=MUTED, fontsize=10, va="center")
        self.clock = self.fig.text(0.985, 0.955, "", color=FG, fontsize=13, ha="right", va="center", family="DejaVu Sans Mono")
        self.note = self.fig.text(0.985, 0.905, "", color=MUTED, fontsize=9.5, ha="right", va="center", family="DejaVu Sans Mono")

        self.ax3d = self.fig.add_axes([0.0, 0.03, 0.525, 0.84], facecolor=BG)
        self.ax3d.set_axis_off()
        s = renderer.size
        self.im3d = self.ax3d.imshow(np.zeros((s, s, 3)), extent=(0, s, s, 0), interpolation="bicubic")
        self.ax3d.set_xlim(0, s)
        self.ax3d.set_ylim(s, 0)
        self.edges = [self.ax3d.plot(x, y, color="#566074", linewidth=0.7)[0] for x, y in renderer.box_edges(CAMERA_START)]
        self.ax3d.text(0.02, 0.97, "volume 3D, com um octante removido", transform=self.ax3d.transAxes, color=MUTED, fontsize=10, va="top")

        placements = {"xy": [0.545, 0.47, 0.205, 0.365], "xz": [0.775, 0.47, 0.205, 0.365], "yz": [0.545, 0.05, 0.205, 0.365]}
        labels = {"xy": ("x", "y"), "xz": ("x", "z"), "yz": ("y", "z")}
        self.planes = {}
        blank = np.zeros((meta["ny"], meta["nx"], 3))
        for name, rect in placements.items():
            ax = self.fig.add_axes(rect, facecolor=BG)
            self.planes[name] = ax.imshow(blank, interpolation="nearest", origin="lower", aspect="equal")
            ax.set_title(f"plano {name} pela fonte", color=MUTED, fontsize=9.5, pad=3)
            ax.set_xlabel(labels[name][0], color=MUTED, fontsize=8, labelpad=1)
            ax.set_ylabel(labels[name][1], color=MUTED, fontsize=8, labelpad=1)
            ax.set_xticks([])
            ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_color("#3a4150")

        self.ax_err = self.fig.add_axes([0.815, 0.115, 0.165, 0.29], facecolor=BG)
        self.ax_err.set_title("erro relativo L2 × FP64", color=MUTED, fontsize=9.5, pad=3)
        t = np.array(steps, dtype=float) * meta["dt"]
        err = np.array(error_curve, dtype=float)
        valid = np.isfinite(err) & (err > 0)
        self.ax_err.set_yscale("log")
        if valid.any():
            self.ax_err.plot(t[valid], err[valid], color="#ffb454", linewidth=1.3)
            self.ax_err.set_ylim(max(err[valid].min() * 0.5, 1e-17), max(err[valid].max() * 2, 1e-15))
            self.marker, = self.ax_err.plot([t[0]], [err[valid][0]], "o", color=FG, markersize=4)
        else:
            self.ax_err.set_ylim(1e-17, 1e-15)
            self.ax_err.text(0.5, 0.5, "referência", transform=self.ax_err.transAxes, color=MUTED, ha="center", va="center", fontsize=10)
            self.marker = None
        self.err, self.t = err, t
        self.ax_err.set_xlim(t[0], t[-1])
        self.ax_err.set_xlabel("t (s)", color=MUTED, fontsize=8, labelpad=1)
        self.ax_err.tick_params(colors=MUTED, labelsize=7, length=2)
        self.ax_err.minorticks_off()
        for sp in self.ax_err.spines.values():
            sp.set_color("#3a4150")

        cax = self.fig.add_axes([0.03, 0.055, 0.26, 0.018])
        if kind == "values":
            sm = ScalarMappable(norm=Normalize(0, 1), cmap=VALUE_CMAP)
            cb = self.fig.colorbar(sm, cax=cax, orientation="horizontal")
            ticks = [0.0, 0.25, 0.5, 0.75, 1.0]
            cb.set_ticks(ticks)
            cb.set_ticklabels([f"{scales.value_inverse(u):.1e}" if u != 0.5 else "0" for u in ticks])
            cb.set_label("p (escala arcsinh)", color=MUTED, fontsize=8, labelpad=1)
        else:
            sm = ScalarMappable(norm=Normalize(DIFF_LOG_MIN, DIFF_LOG_MAX), cmap=DIFF_CMAP)
            cb = self.fig.colorbar(sm, cax=cax, orientation="horizontal")
            cb.set_ticks([-14, -11, -8, -5, -2, 1])
            cb.set_ticklabels(["1e-14", "1e-11", "1e-8", "1e-5", "1e-2", "10"])
            cb.set_label("|p − p FP64|", color=MUTED, fontsize=8, labelpad=1)
        cb.ax.tick_params(colors=MUTED, labelsize=7, length=2)
        cb.outline.set_edgecolor("#3a4150")

    def update(self, index, image, planes, azimuth, note):
        self.im3d.set_data(image)
        for line, (x, y) in zip(self.edges, self.renderer.box_edges(azimuth)):
            line.set_data(x, y)
        for name, rgb in planes.items():
            self.planes[name].set_data(rgb)
        step = self.steps[index]
        self.clock.set_text(f"passo {step:4d}   t = {self.t[index]:.3f} s")
        self.note.set_text(note)
        if self.marker is not None and np.isfinite(self.err[index]) and self.err[index] > 0:
            self.marker.set_data([self.t[index]], [self.err[index]])
        self.fig.canvas.draw()
        return np.asarray(self.fig.canvas.buffer_rgba())[..., :3]


def encoder(path, fps):
    return subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{WIDTH}x{HEIGHT}", "-r", str(fps),
         "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart", path],
        stdin=subprocess.PIPE)


def voxel_style(kind, volume, scales, keep):
    """Cor e opacidade de cada voxel, e a máscara dos que aparecem."""
    v = volume.ravel().astype(np.float64)
    bad = ~np.isfinite(v)
    if kind == "values":
        u = scales.value(np.nan_to_num(v))
        strength = np.abs(u - 0.5) * 2.0
        alpha = 0.55 * strength ** 2.2
        rgb = rgb_of(u, VALUE_CMAP)
    else:
        u = Scales.difference(np.nan_to_num(v))
        alpha = 0.32 * u ** 3.0
        rgb = rgb_of(u, DIFF_CMAP)
    alpha = np.where(bad, 0.8, alpha)
    rgb[bad] = NONFINITE_RGB
    mask = (alpha > 0.004) & keep
    return rgb[mask], alpha[mask], mask


def render_video(job):
    label, description, directory, ref_dir, kind, out_path, scales_args, fps, error_curve = job
    samples, ref = Samples(directory), Samples(ref_dir)
    if samples.steps != ref.steps:
        raise SystemExit(f"{label}: passos diferentes da referência")
    scales = Scales(*scales_args)
    renderer = VolumeRenderer((samples.m["mz"], samples.m["my"], samples.m["mx"]))
    what = "campo p" if kind == "values" else "diferença para a referência FP64"
    grid = f"malha {samples.m['nx']}³ · {samples.steps[-1]} passos"
    frame = Frame(f"Fletcher TTI · {label}", f"{what} · {grid} · {description}", kind, scales, samples.m, renderer, error_curve, samples.steps)
    ff = encoder(out_path, fps)
    n = len(samples.steps)
    for i, step in enumerate(samples.steps):
        azimuth = CAMERA_START + CAMERA_TURN * i / max(n - 1, 1)
        s = samples.read(step)
        nonfinite = int(sum(int((~np.isfinite(s[k])).sum()) for k in ("xy", "xz", "yz", "vol")))
        if kind == "values":
            fields = s
            note = f"máx |p| = {np.nanmax(np.abs(s['vol'][np.isfinite(s['vol'])])) if np.isfinite(s['vol']).any() else float('nan'):.2e}"
        else:
            r = ref.read(step)
            fields = {k: s[k].astype(np.float64) - r[k].astype(np.float64) for k in s}
            finite = fields["vol"][np.isfinite(fields["vol"])]
            note = f"máx |Δ| = {np.abs(finite).max() if finite.size else float('nan'):.2e}"
        if nonfinite:
            note += f"   não finitos: {nonfinite}"
        rgb, alpha, mask = voxel_style(kind, fields["vol"], scales, renderer.keep)
        image = renderer.render(rgb, alpha, mask, azimuth) if mask.any() else np.broadcast_to(BACKGROUND, (renderer.size, renderer.size, 3))
        planes = {}
        for name in ("xy", "xz", "yz"):
            a = fields[name]
            bad = ~np.isfinite(a)
            if kind == "values":
                planes[name] = colorize_plane(scales.value(np.nan_to_num(a.astype(np.float64))), VALUE_CMAP, bad)
            else:
                planes[name] = colorize_plane(Scales.difference(np.nan_to_num(a)), DIFF_CMAP, bad)
        ff.stdin.write(frame.update(i, image, planes, azimuth, note).tobytes())
    ff.stdin.close()
    if ff.wait() != 0:
        raise SystemExit(f"ffmpeg falhou em {out_path}")
    plt.close(frame.fig)
    return out_path


def error_table(campaign, precision, ref, m):
    """Erros no volume amostrado, por passo (em double)."""
    s = Samples(os.path.join(campaign, precision))
    rows = []
    for step in s.steps:
        a = s.read(step)["vol"].astype(np.float64)
        b = ref.read(step)["vol"].astype(np.float64)
        finite = np.isfinite(a)
        d = a[finite] - b[finite]
        ref_l2 = float(np.sqrt(np.sum(b ** 2)))
        rows.append({"precision": precision, "step": step, "t_s": step * m["dt"],
                     "relative_l2_error": float(np.sqrt(np.sum(d ** 2))) / ref_l2 if finite.all() and ref_l2 > 0 else float("nan"),
                     "max_abs_error": float(np.abs(d).max()) if d.size else float("nan"),
                     "reference_max_abs": float(np.abs(b).max()),
                     "candidate_max_abs": float(np.abs(a[finite]).max()) if finite.any() else float("nan"),
                     "nonfinite": int((~finite).sum())})
    return rows


def describe(row):
    parts = [f"armazena {row.get('precision_storage')}", f"calcula {row.get('precision_compute')}", f"modelo {row.get('precision_model')}"]
    return " · ".join(parts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign")
    ap.add_argument("output")
    ap.add_argument("--precisions", default="all")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--fps", type=int, default=20)
    args = ap.parse_args()

    with open(os.path.join(args.campaign, "campaign.json")) as f:
        campaign = json.load(f)
    with open(os.path.join(args.campaign, "runs.csv")) as f:
        runs = {r["precision"]: r for r in csv.DictReader(f) if r["status"] == "ok"}
    reference = campaign["reference"]
    if reference not in runs:
        raise SystemExit("a campanha não tem a referência")
    chosen = list(runs) if args.precisions == "all" else [p for p in args.precisions.split(",") if p]
    video_dir = os.path.join(args.output, "videos")
    table_dir = os.path.join(args.output, "tables")
    os.makedirs(video_dir, exist_ok=True)
    os.makedirs(table_dir, exist_ok=True)

    ref = Samples(os.path.join(args.campaign, reference))
    scales = reference_scales(ref)

    table_path = os.path.join(table_dir, "propagation_error_by_step.csv")
    rows = []
    for p in chosen:
        rows += error_table(args.campaign, p, ref, ref.m)
    with open(table_path, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    curves = {p: [r["relative_l2_error"] for r in rows if r["precision"] == p] for p in chosen}

    jobs = []
    for p in chosen:
        d = os.path.join(args.campaign, p)
        for kind in ("values", "difference"):
            out = os.path.join(video_dir, f"fletcher_{campaign['workload']['workload_id']}_{p}_{kind}.mp4")
            jobs.append((p, describe(runs[p]), d, os.path.join(args.campaign, reference), kind, out,
                         (scales.vmax, scales.linear), args.fps, curves[p]))
    with Pool(args.workers) as pool:
        for i, out in enumerate(pool.imap_unordered(render_video, jobs), 1):
            print(f"[{i}/{len(jobs)}] {out}", flush=True)
    manifest = {"schema": "propagation_videos/1", "campaign": campaign["campaign_id"], "workload": campaign["workload"]["workload_id"],
                "reference": reference, "value_scale": {"vmax": scales.vmax, "linear": scales.linear},
                "difference_log10_range": [DIFF_LOG_MIN, DIFF_LOG_MAX], "fps": args.fps,
                "generator": "analysis/render_propagation.py",
                "generator_git_commit": subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(),
                "generator_git_dirty": bool(subprocess.run(["git", "status", "--porcelain", "--", "analysis"], capture_output=True, text=True).stdout.strip()),
                "numpy": np.__version__, "matplotlib": matplotlib.__version__,
                "precisions": chosen}
    with open(os.path.join(args.output, "videos_manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
