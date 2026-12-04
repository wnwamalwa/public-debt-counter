"""
Phase 3 visuals:

  render_sectors  video: what interest cost against what the government spent
                  on education, health, security and other sectors, as bars
                  growing one by one, with interest last
  render_decade   picture: Kenya's public debt ten years ago against today
                  (total, domestic, external, and as % of GDP)
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from PIL import ImageDraw

from render_extra import ORANGE, _ease, _encode, _fade
from render_video import DARK, FPS, GREY, H, W, base_frame, font, load_logo

SITE = "kenyadebtcounter.vercel.app"
SECTOR = (42, 120, 214)       # #2a78d6
COMBINED = (21, 82, 160)


def render_sectors(interest: float, interest_src: str, comp: dict, out_mp4: Path, seconds: float = 14.0) -> Path:
    sectors = sorted(comp["sectors"], key=lambda s: -s[1])
    top = sectors[0]
    rest = sectors[1:]
    combined = sum(v for _, v in rest)
    rows = [(n, v, SECTOR, False) for n, v in sectors]
    rows.append((f"The other {len(rest)} combined", combined, COMBINED, False))
    rows.append(("Interest on public debt", interest, ORANGE, True))
    vmax = max(v for _, v, _, _ in rows) * 1.12
    logos = [load_logo("iea-kenya.png", 80)]
    base = base_frame(f"INTEREST vs WHAT THE GOVERNMENT SPENT, {comp['fy'].upper()}", SITE, logos)
    lab_r, bar_l, bar_r = 400, 418, W - 150
    y0, row_h = 128, 44
    start = lambda k: 0.3 + 0.55 * k if k < len(rows) - 1 else 0.3 + 0.55 * (len(rows) - 1) + 0.8
    t_end = start(len(rows) - 1) + 1.4
    beats = []
    if interest > top[1]:
        beats.append(f"Interest cost more than {top[0].lower()} (KSh {top[1] / 1e9:,.0f} bn)")
    if interest > combined:
        beats.append(f"and more than the other {len(rest)} sectors put together (KSh {combined / 1e9:,.0f} bn)")
    take = ", ".join(beats) + "." if beats else ""
    tmp = Path(tempfile.mkdtemp(prefix="xpost_sectors_"))
    n = int(seconds * FPS)
    for i in range(n):
        t = i / FPS
        im = base.copy()
        d = ImageDraw.Draw(im)
        for k, (name, v, col, hot) in enumerate(rows):
            y = y0 + k * row_h + (14 if k >= len(rows) - 2 else 0) + (10 if hot else 0)
            g = _ease((t - start(k)) / (1.2 if hot else 0.6))
            if g <= 0:
                continue
            f = font("bold" if hot or k == len(rows) - 2 else "regular", 24 if not hot else 26)
            d.text((lab_r, y + row_h / 2 - 4), name, font=f, fill=_fade(DARK, t, start(k), 0.3), anchor="rm")
            w = (bar_r - bar_l) * v / vmax * g
            d.rectangle([bar_l, y + 6, bar_l + max(w, 2), y + row_h - 10], fill=col)
            d.text((bar_l + w + 10, y + row_h / 2 - 4), f"KSh {v * g / 1e9:,.0f} bn", font=f, fill=DARK, anchor="lm")
        if take and t > t_end:
            d.text((W / 2, 566), take, font=font("bold", 23), fill=_fade(DARK, t, t_end), anchor="mm")
        d.text((W / 2, H - 124), f"Sectors (exchequer issues): {comp['source']}.", font=font("regular", 16),
               fill=GREY, anchor="mm")
        d.text((W / 2, H - 103), f"Interest: {interest_src}.", font=font("regular", 16), fill=GREY, anchor="mm")
        im.save(tmp / f"f{i:04d}.png")
    return _encode(tmp, Path(out_mp4))


def render_decade(then: dict, now: dict, out_png: Path) -> Path:
    """then / now: {label, total, domestic, external (KSh), debt_to_gdp (%)}."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from render_wed import GREY as G, _frame

    times = now["total"] / then["total"]
    take = (f"Kenya's public debt is {times:.1f} times what it was in {then['label']}: "
            f"KSh {then['total'] / 1e12:.2f} tn then, KSh {now['total'] / 1e12:.2f} tn now.")
    fig = _frame(f"Kenya's public debt: {then['label']} vs {now['label']}", take, [
        "Source: Kenya Debt Counter (kenyadebtcounter.vercel.app), Institute of Economic Affairs Kenya, from CBK and "
        "National Treasury debt data and KNBS GDP.",
        f"{then['label']}: end-of-month actual figures. {now['label']}: the counter's estimate. Not adjusted for inflation."])
    ax = fig.add_axes([0.21, 0.2, 0.47, 0.56])
    cats = [("Total", "total", "#1baf7a"), ("Domestic", "domestic", "#2a78d6"), ("External", "external", "#eb6834")]
    ys = []
    for k, (name, key, col) in enumerate(cats):
        y = (len(cats) - 1 - k) * 1.0
        ys.append(y)
        ax.barh(y + 0.19, then[key] / 1e12, height=0.34, color=col, alpha=0.38)
        ax.barh(y - 0.19, now[key] / 1e12, height=0.34, color=col)
        ax.text(then[key] / 1e12 + 0.15, y + 0.19, f"{then['label']}: {then[key] / 1e12:.2f} tn", va="center",
                fontsize=7.4, color=G)
        ax.text(now[key] / 1e12 + 0.15, y - 0.19, f"Now: {now[key] / 1e12:.2f} tn  (×{now[key] / then[key]:.1f})",
                va="center", fontsize=7.8, fontweight="bold", color="#0b0b0b")
    ax.set_yticks(ys, [c[0] for c in cats], fontsize=9, fontweight="bold")
    ax.set_xlim(0, now["total"] / 1e12 * 1.45)
    ax.xaxis.set_major_locator(matplotlib.ticker.MultipleLocator(4 if now["total"] > 8e12 else 2))
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f} tn"))
    ax.tick_params(axis="x", labelsize=7, colors="#898781")
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color="#e1e0d9", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#c3c2b7")
    ax.set_title("KSh trillion", fontsize=8, loc="left", color=G)
    # Debt-to-GDP, then and now
    x0 = 0.74
    fig.text(x0, 0.74, "As a share of GDP", fontsize=8.6, fontweight="bold", color="#0b0b0b", va="top")
    for k, (r, lab) in enumerate(((then, then["label"]), (now, now["label"]))):
        y = 0.66 - k * 0.2
        fig.text(x0, y, lab, fontsize=7.6, color=G, va="top")
        fig.text(x0, y - 0.035, f"{r['debt_to_gdp']:.1f}%", fontsize=20, fontweight="bold",
                 color="#1baf7a" if k else "#7dd3b0", va="top")
    diff = now["debt_to_gdp"] - then["debt_to_gdp"]
    fig.text(x0, 0.25, f"{'+' if diff >= 0 else ''}{diff:.1f} points in ten years", fontsize=8, color="#0b0b0b",
             fontweight="bold", va="top")
    fig.savefig(out_png, dpi=200, facecolor="white")
    plt.close(fig)
    return Path(out_png)
