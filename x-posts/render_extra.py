"""
Phase 2 visuals for the X posts:

  render_milestone   video: the counter ticking towards the next trillion, with
                     a progress bar and the days left at today's pace (or, once
                     passed, the trillion just crossed and the next one)
  render_interest    video, split screen: interest paid vs new borrowing, both
                     counting up from zero second by second
  render_cbk_week    picture: the latest CBK Weekly Bulletin against the weeks
                     before it (domestic debt), with external and total debt

Local preview:
  python render_extra.py milestone --total 13.78e12 --gps 36321 --out m.mp4
  python render_extra.py interest --gps 36321 --out i.mp4
"""
from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw

from render_video import (DARK, DEEP_GREEN, FPS, GREY, H, IEA_GREEN, W, WHITE, base_frame, draw_fixed,
                          ffmpeg_exe, fit_size, fmt_int, font, load_logo)

SITE = "kenyadebtcounter.vercel.app"
ORANGE = (194, 65, 12)       # #c2410c, interest on the site
LIGHT = (229, 231, 235)
SECONDS_PER_YEAR = 365 * 86400


def _encode(tmp: Path, out_mp4: Path) -> Path:
    subprocess.run([
        ffmpeg_exe(), "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(tmp / "f%04d.png"),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(out_mp4)], check=True)
    shutil.rmtree(tmp, ignore_errors=True)
    return out_mp4


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _fade(colour, t: float, start: float, length: float = 0.6):
    """colour faded in from white between start and start + length seconds."""
    a = _ease((t - start) / length)
    return tuple(round(255 + (c - 255) * a) for c in colour)


# ---------------------------------------------------------------- milestone
def milestone(total: float, gps: float, now: datetime) -> dict:
    """The next round trillion, how far and how long away at today's pace, and
    the trillion most recently passed (with roughly when, by the same pace)."""
    target_tn = math.floor(total / 1e12) + 1
    target = target_tn * 1e12
    secs = (target - total) / gps if gps > 0 else float("inf")
    passed_tn = target_tn - 1
    since = (total - passed_tn * 1e12) / gps if gps > 0 else float("inf")
    return {
        "target_tn": target_tn, "target": target, "to_go": target - total,
        "days": secs / 86400, "date": (now + timedelta(seconds=secs)) if secs < 3e8 else None,
        "passed_tn": passed_tn, "passed_days_ago": since / 86400,
        "passed_date": (now - timedelta(seconds=since)) if since < 3e8 else None,
    }


def render_milestone(total: float, gps: float, out_mp4: Path, now: datetime | None = None,
                     as_of: str = "", crossed: bool = False, seconds: float = 10.0) -> Path:
    """crossed=False: countdown to the next trillion. crossed=True: the trillion
    just passed, then the countdown to the one after."""
    now = now or datetime.now()
    m = milestone(total, gps, now)
    logos = [load_logo("iea-kenya.png", 80)]
    title = (f"KENYA'S PUBLIC DEBT HAS PASSED KSh {m['passed_tn']} TRILLION" if crossed
             else f"COUNTDOWN TO KSh {m['target_tn']} TRILLION")
    base = base_frame(title, SITE, logos)
    d0 = ImageDraw.Draw(base)
    big = fit_size(d0, "KSh " + fmt_int(total + gps * seconds), "bold", W - 160, 110)
    lo, hi = (m["target"] - 1e12), m["target"]
    bar_l, bar_r, bar_y, bar_h = 140, W - 140, 345, 44
    days = m["days"]
    if crossed:
        when = m["passed_date"].strftime("%-d %b %Y") if m["passed_date"] else ""
        line1 = f"Passed on about {when}, by the counter's estimate"
        line2 = f"Next: KSh {m['target_tn']} trillion in about {days:.0f} days at today's pace"
    else:
        when = m["date"].strftime("%-d %b %Y") if m["date"] else "-"
        left = "less than a day" if days < 1 else ("about 1 day" if days < 1.5 else f"about {days:.0f} days")
        line1 = f"KSh {m['to_go'] / 1e9:,.0f} billion to go: {left} at today's pace"
        line2 = f"Around {when}, if borrowing continues at KSh {fmt_int(gps)} a second"
    tmp = Path(tempfile.mkdtemp(prefix="xpost_milestone_"))
    n = int(seconds * FPS)
    for i in range(n):
        t = i / FPS
        im = base.copy()
        d = ImageDraw.Draw(im)
        value = total + gps * t
        draw_fixed(d, "KSh " + fmt_int(value), W // 2, 150, big, DEEP_GREEN)
        share = (value - lo) / (hi - lo)
        share = min(1.0, max(0.0, share)) * _ease(t / 1.6)
        d.rounded_rectangle([bar_l, bar_y, bar_r, bar_y + bar_h], 22, fill=LIGHT)
        if share > 0.001:
            d.rounded_rectangle([bar_l, bar_y, max(bar_l + (bar_r - bar_l) * share, bar_l + bar_h), bar_y + bar_h],
                                22, fill=IEA_GREEN)
        d.text((bar_l, bar_y + bar_h + 12), f"KSh {m['target_tn'] - 1} tn", font=font("bold", 26), fill=GREY)
        d.text((bar_r, bar_y + bar_h + 12), f"KSh {m['target_tn']} tn", font=font("bold", 26), fill=DARK, anchor="ra")
        pct = f"{(value - lo) / (hi - lo) * 100:.1f}%"
        fill_r = bar_l + (bar_r - bar_l) * share
        if share >= 0.12:
            d.text((fill_r - 16, bar_y + bar_h / 2), pct, font=font("bold", 24), fill=WHITE, anchor="rm")
        elif t > 1.6:
            d.text((max(fill_r, bar_l + bar_h) + 14, bar_y + bar_h / 2), pct, font=font("bold", 24), fill=DARK, anchor="lm")
        d.text((W / 2, 470), line1, font=font("bold", 36), fill=_fade(DARK, t, 1.2), anchor="mm")
        d.text((W / 2, 522), line2, font=font("regular", 28), fill=_fade(GREY, t, 2.0), anchor="mm")
        if as_of:
            d.text((W / 2, H - 130), as_of + " · a projection at today's rate, not a forecast",
                   font=font("regular", 22), fill=GREY, anchor="mm")
        im.save(tmp / f"f{i:04d}.png")
    return _encode(tmp, Path(out_mp4))


# ---------------------------------------------------------------- interest vs new borrowing
BLUE = (42, 120, 214)        # #2a78d6, taxes


def _wrap_centre(d, text: str, y: int, f, fill, max_w: int = W - 160, gap: int = 8) -> int:
    """Draw text centred, wrapped to max_w; returns the y below it."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    for ln in lines:
        d.text((W / 2, y), ln, font=f, fill=fill, anchor="ma")
        y += f.size + gap
    return y


def render_interest(interest_year: float, primary_balance_year: float, gps: float, fy: str,
                    out_mp4: Path, seconds: float = 15.0) -> Path:
    """Where the interest money comes from, in three steps:
      1. every second the government pays X in interest (a counter from zero);
      2. a bar of that second's interest fills in two parts: borrowed (the
         counter's new debt per second) and paid from taxes (the rest);
      3. the takeaway: in effect, new borrowing goes to paying interest.
    If borrowing is larger than interest (a primary deficit), the bar shows
    borrowing split into interest and other spending instead."""
    ips = interest_year / SECONDS_PER_YEAR
    logos = [load_logo("iea-kenya.png", 80)]
    base = base_frame("WHERE KENYA'S NEW BORROWING GOES", SITE, logos)
    surplus = ips >= gps
    if surplus:
        whole, first, second = ips, gps, ips - gps
        q = "Where does that money come from?"
        lab1, lab2 = "Borrowed", "From taxes"
        col1, col2 = DEEP_GREEN, BLUE
        take1 = f"Borrowing covers {first / whole * 100:.0f}% of the interest bill."
        take2 = "In effect, Kenya borrows to pay interest on the debt it already has."
    else:
        whole, first, second = gps, ips, gps - ips
        q = "Where does the new borrowing go?"
        lab1, lab2 = "Interest", "Other spending"
        col1, col2 = ORANGE, BLUE
        take1 = f"{first / whole * 100:.0f}% of new borrowing goes to interest."
        take2 = f"The debt grows by KSh {fmt_int(gps)} every second."
    pb = (f"primary surplus KSh {primary_balance_year / 1e9:,.0f} bn" if primary_balance_year >= 0
          else f"primary deficit KSh {-primary_balance_year / 1e9:,.0f} bn")
    src = (f"Interest: Budget {fy}, KSh {interest_year / 1e9:,.0f} bn a year ({pb}; Annual Borrowing Plan). "
           "Borrowed: the counter's rate.")
    big = font("bold", 80)
    bar_l, bar_r, bar_y, bar_h = 110, W - 110, 388, 66
    t2, t3 = 4.0, 9.0  # when steps 2 and 3 begin
    tmp = Path(tempfile.mkdtemp(prefix="xpost_interest_"))
    n = int(seconds * FPS)
    for i in range(n):
        t = i / FPS
        im = base.copy()
        d = ImageDraw.Draw(im)
        # Step 1, always on top: the interest bill per second
        d.text((W / 2, 116), "Every second, the government pays", font=font("regular", 32), fill=DARK, anchor="ma")
        d.text((W / 2, 158), f"KSh {fmt_int(ips)}", font=big, fill=ORANGE, anchor="ma")
        d.text((W / 2, 262), "in interest on its debt", font=font("regular", 32), fill=DARK, anchor="ma")
        if t < t2:
            # Count the interest paid since the video started, to make "every second" concrete
            d.text((W / 2, 405), f"Paid since this video started: KSh {fmt_int(ips * t)}",
                   font=font("bold", 34), fill=_fade(ORANGE, t, 0.5), anchor="mm")
            d.text((W / 2, 455), f"That is KSh {ips * 86400 / 1e9:.2f} billion a day.",
                   font=font("regular", 30), fill=_fade(GREY, t, 1.5), anchor="mm")
        else:
            # Step 2: the bar
            d.text((W / 2, 372), q, font=font("bold", 30), fill=_fade(DARK, t, t2), anchor="mb")
            grow = _ease((t - t2 - 0.4) / 1.6)
            grow2 = _ease((t - t2 - 2.2) / 1.0)
            x_mid = bar_l + (bar_r - bar_l) * first / whole
            d.rectangle([bar_l, bar_y, bar_r, bar_y + bar_h], outline=LIGHT, width=3)
            if grow > 0:
                d.rectangle([bar_l, bar_y, bar_l + (x_mid - bar_l) * grow, bar_y + bar_h], fill=col1)
            if grow2 > 0:
                d.rectangle([x_mid, bar_y, x_mid + (bar_r - x_mid) * grow2, bar_y + bar_h], fill=col2)
            if grow >= 1:
                d.text((bar_l + 20, bar_y + bar_h / 2), f"{lab1}: KSh {fmt_int(first)}", font=font("bold", 32),
                       fill=WHITE, anchor="lm")
                d.text((bar_l, bar_y + bar_h + 14), f"{first / whole * 100:.0f}%", font=font("bold", 28),
                       fill=col1, anchor="la")
            if grow2 >= 1:
                d.text((bar_r, bar_y + bar_h + 14), f"{lab2}: KSh {fmt_int(second)} ({second / whole * 100:.0f}%)",
                       font=font("bold", 28), fill=col2, anchor="ra")
            if t >= t3:
                d.text((W / 2, 528), take1, font=font("bold", 34), fill=_fade(DARK, t, t3), anchor="mm")
                _wrap_centre(d, take2, 556, font("regular", 28), _fade(DARK, t, t3 + 0.8), max_w=W - 160, gap=6)
        d.text((W / 2, H - 104), src, font=font("regular", 17), fill=GREY, anchor="mm")
        im.save(tmp / f"f{i:04d}.png")
    return _encode(tmp, Path(out_mp4))


# ---------------------------------------------------------------- CBK weekly bulletin
def render_cbk_week(rows: list[dict], monthly: dict | None, out_png: Path) -> Path:
    """rows: bulletins, oldest first, each {date, dom_bn, dom_as_at, ext_usd_bn,
    ext_month}; the last is this week's. monthly: the latest Public Debt month
    {month, domestic_bn, external_bn, total_bn, provisional} or None."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from render_wed import GREY as G, _frame

    rows = rows[-12:]
    cur, prev = rows[-1], (rows[-2] if len(rows) > 1 else None)
    chg = cur["dom_bn"] - prev["dom_bn"] if prev else None
    word = "" if chg is None else ("up" if chg > 0.05 else "down" if chg < -0.05 else "unchanged at")
    take = (f"Domestic debt KSh {cur['dom_bn']:,.1f} bn on {cur['dom_as_at']:%-d %b}, "
            + (f"{word} KSh {abs(chg):,.1f} bn in a week" if chg is not None and word != "unchanged at"
               else "unchanged from the week before")
            + (f"; up KSh {cur['dom_bn'] - rows[0]['dom_bn']:,.0f} bn in {len(rows) - 1} weeks" if len(rows) > 2 else ""))
    fig = _frame(f"CBK Weekly Bulletin, {cur['date']:%-d %B %Y}: Kenya's public debt", take, [
        "Source: Central Bank of Kenya, Weekly Bulletin (Government Domestic Debt and Public Debt tables), "
        "as entered in the Kenya Debt Counter's sheet.",
        f"Kenya Debt Counter ({SITE}), Institute of Economic Affairs Kenya."])
    ax = fig.add_axes([0.085, 0.2, 0.55, 0.56])
    xs = list(range(len(rows)))
    vals = [r["dom_bn"] for r in rows]
    # A line, not bars: the axis does not start at zero (weekly moves are small).
    ax.plot(xs, vals, color="#2a78d6", linewidth=2, marker="o", markersize=4, zorder=3)
    ax.plot([xs[-1]], [vals[-1]], marker="o", markersize=8, color="#2a78d6", markeredgecolor="white",
            markeredgewidth=1.5, zorder=4)
    lo = min(vals)
    span = max(vals) - lo or 1
    ax.set_ylim(lo - span * 0.25, max(vals) + span * 0.3)
    for x, v in zip(xs, vals):
        if x in (0, len(rows) - 1):
            ax.text(x, v + span * 0.06, f"{v:,.0f}", ha="center", va="bottom", fontsize=8,
                    fontweight="bold" if x == len(rows) - 1 else "normal", color=DARK_HEX)
    ax.set_xticks(xs, [r["dom_as_at"].strftime("%-d %b") for r in rows], fontsize=6.6, rotation=0, color=G)
    ax.set_xlim(-0.4, len(rows) - 0.6)
    ax.tick_params(axis="y", labelsize=7, colors="#898781")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.grid(axis="y", color="#e1e0d9", linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#c3c2b7")
    ax.set_title("Domestic debt, week by week (KSh billion; the axis does not start at zero)", fontsize=9, fontweight="bold", loc="left",
                 color=DARK_HEX, pad=8)
    # Side panel: the figures in words
    x0, y = 0.68, 0.74
    def stat(label, value, sub, colour):
        nonlocal y
        fig.text(x0, y, label, fontsize=7.6, color=G, va="top")
        fig.text(x0, y - 0.035, value, fontsize=13, fontweight="bold", color=colour, va="top")
        fig.text(x0, y - 0.092, sub, fontsize=6.8, color=G, va="top")
        y -= 0.165
    stat(f"Domestic debt, {cur['dom_as_at']:%-d %b %Y}", f"KSh {cur['dom_bn']:,.1f} bn",
         ("" if chg is None else f"{'+' if chg >= 0 else '-'}KSh {abs(chg):,.1f} bn on the week before"), "#2a78d6")
    stat(f"External debt, {cur['ext_month']:%B %Y}", f"US$ {cur['ext_usd_bn']:,.2f} bn",
         (f"KSh {monthly['external_bn']:,.0f} bn" if monthly and monthly["month"] == cur["ext_month"] else "")
         + (" (provisional)" if monthly and monthly.get("provisional") else ""), "#eb6834")
    if monthly:
        stat(f"Total public debt, {monthly['month']:%B %Y}", f"KSh {monthly['total_bn'] / 1000:,.2f} tn",
             "CBK's latest month" + (", provisional" if monthly.get("provisional") else ""), "#1baf7a")
    fig.savefig(out_png, dpi=200, facecolor="white")
    plt.close(fig)
    return Path(out_png)


DARK_HEX = "#0b0b0b"


def cbk_values(rows: list[dict], monthly: dict | None) -> dict:
    cur, prev = rows[-1], (rows[-2] if len(rows) > 1 else None)
    chg = cur["dom_bn"] - prev["dom_bn"] if prev else 0.0
    fy_start = date(cur["dom_as_at"].year - (cur["dom_as_at"].month < 7), 7, 1)
    v = {
        "cbk_date": f"{cur['date']:%-d %b %Y}",
        "cbk_dom": f"KSh {cur['dom_bn']:,.1f} billion",
        "cbk_dom_as_at": f"{cur['dom_as_at']:%-d %b}",
        "cbk_dom_change": (f"up KSh {chg:,.1f} billion" if chg > 0.05 else
                           f"down KSh {-chg:,.1f} billion" if chg < -0.05 else "unchanged"),
        "cbk_ext_usd": f"US$ {cur['ext_usd_bn']:,.2f} billion",
        "cbk_ext_month": f"{cur['ext_month']:%B %Y}",
        "cbk_total": None, "cbk_total_month": None, "cbk_dom_fy_change": None,
    }
    if monthly:
        v["cbk_total"] = f"KSh {monthly['total_bn'] / 1000:,.2f} trillion"
        v["cbk_total_month"] = f"{monthly['month']:%B %Y}"
    base = [r for r in rows if r["dom_as_at"] <= fy_start]
    if base:
        v["cbk_dom_fy_change"] = f"KSh {cur['dom_bn'] - base[-1]['dom_bn']:,.0f} billion"
    return v


CBK_KEYS = ["cbk_date", "cbk_dom", "cbk_dom_as_at", "cbk_dom_change", "cbk_ext_usd", "cbk_ext_month",
            "cbk_total", "cbk_total_month", "cbk_dom_fy_change"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["milestone", "crossed", "interest"])
    ap.add_argument("--total", type=float, default=13.78e12)
    ap.add_argument("--gps", type=float, default=36321)
    ap.add_argument("--out", default="preview.mp4")
    a = ap.parse_args()
    if a.kind == "interest":
        print(render_interest(1_254_238e6, 109_047e6, a.gps, "FY 2026/27", Path(a.out)))
    else:
        print(render_milestone(a.total, a.gps, Path(a.out), crossed=a.kind == "crossed",
                               as_of=datetime.now().strftime("As at %-d %b %Y, %H:%M EAT")))
