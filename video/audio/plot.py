"""Tiny PNG line-plot helper (PIL only; matplotlib isn't in the venv)."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont

COLORS = ["#1f5fbf", "#c0392b", "#2e8b57", "#8e44ad", "#d68910", "#17a2b8", "#555555", "#e84393"]


def _font(size=14):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def plot(path, series, xlim, ylim, logx=False, vlines=(), shade=(), title="", xlabel="", ylabel="",
         size=(1600, 600), xticks=None, yticks=None):
    """series: [(xs, ys, label)] ; vlines: [(x, label)] ; shade: [(x0, x1)]"""
    W, H = size; L, R, T, B = 70, 20, 40, 50
    im = Image.new("RGB", size, "white"); d = ImageDraw.Draw(im); f = _font(13)
    tx = (lambda x: np.log10(np.maximum(x, 1e-9))) if logx else (lambda x: np.asarray(x, float))
    x0, x1 = tx(xlim[0]), tx(xlim[1])
    px = lambda x: L + (tx(x) - x0) / (x1 - x0) * (W - L - R)
    py = lambda y: T + (1 - (np.asarray(y, float) - ylim[0]) / (ylim[1] - ylim[0])) * (H - T - B)
    for a, b in shade:
        d.rectangle([px(a), T, px(b), H - B], fill="#eeeeee")
    for y in (yticks if yticks is not None else np.linspace(ylim[0], ylim[1], 6)):
        d.line([L, py(y), W - R, py(y)], fill="#e0e0e0"); d.text((5, py(y) - 7), f"{y:g}", fill="black", font=f)
    xt = xticks if xticks is not None else ([20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000] if logx else np.linspace(xlim[0], xlim[1], 11))
    for x in xt:
        if xlim[0] <= x <= xlim[1]:
            d.line([px(x), T, px(x), H - B], fill="#e8e8e8"); d.text((px(x) - 12, H - B + 5), f"{x:g}", fill="black", font=f)
    for i, (x, lab) in enumerate(vlines):
        d.line([px(x), T, px(x), H - B], fill="#999999", width=1)
        d.text((px(x) + 2, T + 2 + 14 * (i % 3)), str(lab), fill="#444444", font=f)
    for i, (xs, ys, lab) in enumerate(series):
        c = COLORS[i % len(COLORS)]
        xs = np.asarray(xs); ys = np.clip(np.asarray(ys, float), ylim[0], ylim[1])
        m = (xs >= xlim[0]) & (xs <= xlim[1])
        pts = list(zip(px(xs[m]).tolist(), py(ys[m]).tolist()))
        if len(pts) > 1:
            d.line(pts, fill=c, width=2)
        d.text((W - R - 260, T + 16 * i), "— " + lab, fill=c, font=f)
    d.rectangle([L, T, W - R, H - B], outline="black")
    d.text((L, 10), title, fill="black", font=_font(16))
    d.text((W // 2, H - 20), xlabel, fill="black", font=f); d.text((5, 15), ylabel, fill="black", font=f)
    im.save(path)
