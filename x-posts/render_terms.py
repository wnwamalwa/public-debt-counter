"""
Render "Kenya's public debt by president": total, domestic and external debt
(KSh trillion, nominal) with each president's term shaded and labelled with
the debt added and the average a year, as in Chart 1 on the dashboard
(Explore -> Evolution of Kenya's Debt Stock, "Debt by president"), plus the
total projected at today's pace to 31 December (dashed).

term_stats()          the per-president figures (same method as the site's
                      termStats(): figure at or before the start of the term
                      against the figure at or before its end, or today)
render_terms_chart()  a PNG of the chart
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from PIL import Image  # noqa: E402

HERE = Path(__file__).resolve().parent

# The dashboard's terms and colours (webapp/src/components/DebtNominalChart.tsx)
REGIMES = [
    ("Moi", None, "2002-12-30", None),  # not assessed: the data start partway through the term
    ("Kibaki", "2002-12-30", "2013-04-09", "#dcfce7"),
    ("Uhuru", "2013-04-09", "2022-09-13", "#fef3c7"),
    ("Ruto", "2022-09-13", None, "#fce7f3"),
]
SERIES = [("total", "Total", "#1baf7a"), ("domestic", "Domestic", "#2a78d6"), ("external", "External", "#eb6834")]
# Key episodes, numbered on the Total line and listed beside the chart.
# The dashboard's DEBT_EVENTS (webapp/src/components/ChartLayers.tsx) plus
# the 2022-23 shilling slide, the 2024 protests and the rating changes.
EVENTS = [
    ("2008-09-15", "Sep 2008", "Global financial crisis"),
    ("2014-06-01", "Jun 2014", "First Eurobond (US$2 bn); SGR railway loan from China Exim Bank"),
    ("2018-02-28", "Feb 2018", "Second Eurobond (US$2 bn)"),
    ("2020-03-13", "Mar 2020", "COVID-19: borrowing rises to fund the response"),
    ("2021-04-02", "Apr 2021", "IMF approves a US$2.34 bn support programme"),
    ("2022-07-01", "2022-23", "Global interest rates rise; the shilling slides from about 113 to 156 "
                              "per US$, raising external debt in shillings"),
    ("2024-02-15", "Feb 2024", "US$1.5 bn Eurobond to buy back the June 2024 bond; the shilling then recovers"),
    ("2024-06-25", "Jun-Aug 2024", "Finance Bill protests; the tax increases are withdrawn and "
                                   "Moody's, Fitch and S&P downgrade Kenya"),
    ("2025-02-27", "Feb 2025", "US$1.5 bn Eurobond to buy back part of the 2027 bond"),
    ("2025-08-22", "Aug 2025-Jan 2026", "S&P and Moody's upgrade Kenya"),
]
HEADER = "#15803d"
DARK = "#0b0b0b"
GREY = "#52514e"
GRID = "#e1e0d9"
YEAR_DAYS = 365.25


def _font_family() -> list[str]:
    have = {f.name for f in font_manager.fontManager.ttflist}
    return [n for n in ("Inter", "Arial", "Helvetica", "DejaVu Sans") if n in have] or ["sans-serif"]


def _d(s: str) -> date:
    return datetime.strptime(s[:10], "%Y-%m-%d").date()


def rows_with_live(history: list[dict], live: dict | None) -> list[dict]:
    rows = sorted(({"date": str(r["date"])[:10], **{k: float(r[k]) for k, _, _ in SERIES}}
                   for r in history if all(r.get(k) is not None for k, _, _ in SERIES)),
                  key=lambda r: r["date"])
    if live:
        rows = [r for r in rows if r["date"] < live["date"]] + [live]
    if len(rows) < 24:
        raise ValueError(f"only {len(rows)} months of debt history")
    return rows


def term_stats(rows: list[dict]) -> list[dict]:
    """Debt added under each president: total at (or just before) the start
    of the term against the total at (or just before) its end, or today."""
    first, last = rows[0], rows[-1]

    def at_or_before(day: date) -> dict | None:
        found = None
        for r in rows:
            if _d(r["date"]) <= day:
                found = r
            else:
                break
        return found

    out = []
    for label, start, end, fill in REGIMES:
        s_day = _d(start) if start else _d(first["date"])
        e_day = _d(end) if end else _d(last["date"])
        if e_day <= _d(first["date"]):
            continue
        s_row = at_or_before(s_day) or first
        e_row = (at_or_before(e_day) or last) if end else last
        years = (_d(e_row["date"]) - _d(s_row["date"])).days / YEAR_DAYS
        if years <= 0:
            continue
        added = e_row["total"] - s_row["total"]
        out.append({"label": label, "fill": fill, "start": start, "end": end,
                    "from_total": s_row["total"], "to_total": e_row["total"],
                    "partial": not start or _d(first["date"]) > _d(start),
                    "added": added, "per_year": added / years, "years": years})
    return out


def render_terms_chart(history: list[dict], live: dict | None, projection: dict | None,
                       out_png: Path, title: str | None = None, units_note: str | None = None,
                       deflate=None) -> Path:
    """projection: {"date": "2026-12-31", "total": ...} drawn dashed from today."""
    rows = rows_with_live(history, live)
    if deflate:  # e.g. to today's shillings: deflate(date, value) -> value
        rows = [{"date": r["date"], **{k: deflate(r["date"], r[k]) for k, _, _ in SERIES}} for r in rows]
    stats = {t["label"]: t for t in term_stats(rows)}
    xs = [datetime.strptime(r["date"], "%Y-%m-%d") for r in rows]
    x0 = datetime(2000, 1, 1)
    x_proj = datetime.strptime(projection["date"], "%Y-%m-%d") if projection else xs[-1]
    x_end = max(xs[-1], x_proj)

    plt.rcParams.update({"font.family": _font_family(), "font.size": 11})
    fig = plt.figure(figsize=(8, 5), dpi=200)  # 1600 x 1000 px
    fig.patch.set_facecolor("white")
    fig.add_artist(plt.Rectangle((0, 0.915), 1, 0.085, transform=fig.transFigure, color=HEADER, zorder=5))
    fig.text(0.5, 0.957, title or "Kenya's public debt by president and key episodes (KSh trillion, not adjusted for inflation)",
             fontsize=11.5, fontweight="bold", color="white", ha="center", va="center", zorder=6)
    logo_path = HERE / "assets" / "iea-kenya.png"
    if logo_path.exists():
        lax = fig.add_axes([0.01, 0.015, 0.075, 0.075])
        lax.imshow(Image.open(logo_path))
        lax.axis("off")
    fig.text(0.095, 0.052, units_note or ("Source: Kenya Debt Counter (kenyadebtcounter.vercel.app), Institute of Economic Affairs Kenya, "
             "from Central Bank of Kenya data."), fontsize=7.2, color=GREY, va="center")
    fig.text(0.095, 0.027, "Net increase: change in total public debt over each term (Ruto: to today). Moi not assessed. "
             "Red dashes: today's pace continued to 31 Dec.", fontsize=7.2, color=GREY, va="center")

    ax = fig.add_axes([0.055, 0.13, 0.555, 0.765])
    top = max(max(r["total"] for r in rows), projection["total"] if projection else 0) / 1e12
    y_top = (int(top // 2) + 1) * 2 + 2  # room for the term labels
    ax.set_ylim(0, y_top)
    ax.set_xlim(x0, x_end)
    ax.set_yticks(range(0, y_top + 1, 2))
    ax.set_yticklabels([str(t) for t in range(0, y_top + 1, 2)], fontsize=8.5, color="#898781")
    # Year labels counted back from the latest year, so the current year is always labelled
    last_year = xs[-1].year
    ax.set_xticks([datetime(y, 1, 1) for y in range(last_year, x0.year - 1, -4) if datetime(y, 1, 1) >= x0][::-1])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.tick_params(axis="x", labelsize=8.5, colors="#898781", length=0, pad=5)
    ax.tick_params(axis="y", length=0, pad=4)
    ax.grid(True, axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color("#c3c2b7")

    # Shaded terms with their labels
    for label, start, end, fill in REGIMES:
        if not fill:  # left blank (Moi: not assessed)
            continue
        a = max(x0, datetime.strptime(start, "%Y-%m-%d")) if start else x0
        b = datetime.strptime(end, "%Y-%m-%d") if end else x_end
        ax.axvspan(a, b, color=fill, zorder=0, lw=0)
        ax.axvline(a, color="#c3c2b7", lw=0.8, zorder=1)
        mid = a + (b - a) / 2
        ax.text(mid, y_top - 0.45, label, ha="center", va="top", fontsize=9.5, fontweight="bold", color=DARK)
        t = stats.get(label)
        if t and not t["partial"]:
            ax.text(mid, y_top - 1.2, "Net increase", ha="center", va="top", fontsize=6.5, color="#334155")
            sign = "+" if t["added"] >= 0 else "−"
            ax.text(mid, y_top - 1.7, f"{sign}KSh {abs(t['added']) / 1e12:.2f} tn", ha="center", va="top",
                    fontsize=7.5, fontweight="bold", color="#1e293b")
            ax.text(mid, y_top - 2.3, f"{'' if t['per_year'] >= 0 else chr(0x2212)}{abs(t['per_year']) / 1e9:,.0f} bn/yr", ha="center", va="top",
                    fontsize=7, color="#334155")

    # The three series, and their values today at the right
    for key, name, colour in SERIES:
        ys = [r[key] / 1e12 for r in rows]
        ax.plot(xs, ys, color=colour, lw=1.6, solid_capstyle="round", zorder=3)
        ax.plot([xs[-1]], [ys[-1]], "o", color=colour, ms=3.5, zorder=4)
    labels = [(rows[-1][k] / 1e12, f"{rows[-1][k] / 1e12:.2f} {n}", c) for k, n, c in SERIES]
    if projection:
        p = projection["total"] / 1e12
        pdate = datetime.strptime(projection["date"], "%Y-%m-%d")
        ax.plot([xs[-1], x_proj], [rows[-1]["total"] / 1e12, p], color="#b91c1c", lw=1.8,
                ls=(0, (2, 1.5)), zorder=3)
        ax.plot([x_proj], [p], "o", color="#b91c1c", ms=5, mfc="white", mew=1.6, zorder=5)
        labels[0] = (rows[-1]["total"] / 1e12, f"{rows[-1]['total'] / 1e12:.2f} Total\ntoday", SERIES[0][2])
        # The projection is only a few weeks wide on a 25-year chart, so call it out.
        ax.annotate(f"Projected, {pdate:%-d %b %Y}:\nKSh {p:.2f} trillion\n(today's pace continued)",
                    xy=(x_proj, p), xytext=(datetime(2007, 7, 1), y_top - 5.4), fontsize=7.5,
                    fontweight="bold", color="#b91c1c", ha="center", va="center", linespacing=1.15,
                    bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="#b91c1c", lw=0.9),
                    arrowprops=dict(arrowstyle="-|>", color="#b91c1c", lw=1.0,
                                    connectionstyle="arc3,rad=0.3", shrinkA=2, shrinkB=4), zorder=6)
    for y, text, colour in labels:
        ax.annotate(text, xy=(x_end, y), xytext=(6, 0), textcoords="offset points", va="center", ha="left",
                    fontsize=7.5, fontweight="bold", color=colour, annotation_clip=False, linespacing=1.1)

    # Numbered episodes on the Total line, with the key on the right
    tx = mdates.date2num(xs)
    ty = [r["total"] / 1e12 for r in rows]

    def total_at(day: datetime) -> float | None:
        x = mdates.date2num(day)
        for i in range(1, len(tx)):
            if tx[i - 1] <= x <= tx[i]:
                f = 0 if tx[i] == tx[i - 1] else (x - tx[i - 1]) / (tx[i] - tx[i - 1])
                return ty[i - 1] + f * (ty[i] - ty[i - 1])
        return None

    shown = []
    prev_day, lift = None, 0.0
    for when_iso, when, text in EVENTS:
        day = datetime.strptime(when_iso, "%Y-%m-%d")
        y = total_at(day)
        if y is None:
            continue
        n = len(shown) + 1
        shown.append((n, when, text))
        # Markers less than ~10 months apart would sit on top of each other:
        # every other one drops below the line, on a thin leader to its point.
        lift = (-1.4 if lift == 0.0 else 0.0) if prev_day and (day - prev_day).days < 300 else 0.0
        prev_day = day
        my = y + lift
        if lift:
            ax.plot([day, day], [y, my], color="#111827", lw=0.6, zorder=6)
            ax.plot([day], [y], "o", ms=2.2, color="#111827", zorder=6)
        ax.plot([day], [my], "o", ms=8.5, color="#111827", mec="white", mew=0.8, zorder=7)
        ax.text(day, my, str(n), ha="center", va="center", fontsize=5.6, fontweight="bold", color="white", zorder=8)
    fig.text(0.735, 0.885, "Key episodes", fontsize=9.5, fontweight="bold", color=DARK, va="top")
    import textwrap
    yy = 0.85
    for n, when, text in shown:
        lines = textwrap.wrap(text, 41)
        fig.text(0.735, yy, f"{n}", fontsize=6.6, fontweight="bold", color="white", va="top", ha="center",
                 bbox=dict(boxstyle="circle,pad=0.18", fc="#111827", ec="none"))
        fig.text(0.752, yy, when, fontsize=6.8, fontweight="bold", color=DARK, va="top")
        fig.text(0.752, yy - 0.022, "\n".join(lines), fontsize=6.6, color="#334155", va="top", linespacing=1.15)
        yy -= 0.021 + 0.0205 * len(lines) + 0.011

    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=200, facecolor="white")
    plt.close(fig)
    return out_png


def append_notes(png: Path, heading: str, notes: list[str], mode: str | None = None) -> Path:
    """Explain the chart in numbered notes, so the explanation travels with the
    picture instead of using up the post's 280 characters.

    mode "separate" (the default; env X_POSTS_NOTES): the notes become their own
    picture, <chart>_notes.png, with the plain text in <chart>_notes.txt for its
    alt text, and post.py posts it as the second picture of the same post. A
    chart with the notes stuck underneath is too tall for the feed, which crops it.
    mode "merge": the notes panel is added under the chart (one tall picture)."""
    import os
    import textwrap
    mode = (mode or os.environ.get("X_POSTS_NOTES") or "separate").strip().lower()
    notes_png = png.with_name(png.stem + "_notes.png")
    notes_txt = png.with_name(png.stem + "_notes.txt")
    merge = mode == "merge"
    width_in = 8
    size, wrap_at, line_in = (7.3, 150, 0.155) if merge else (11.5, 88, 0.235)
    head_size = 9 if merge else 15
    wrapped = [textwrap.wrap(n, wrap_at) for n in notes]
    n_lines = sum(len(w) for w in wrapped)
    gap = 0.05 if merge else 0.12
    top_pad = 0.16 if merge else 0.32
    head_gap = 0.27 if merge else 0.5
    height_in = top_pad + head_gap + line_in * n_lines + gap * len(notes) + (0.0 if merge else 0.45)
    if not merge:
        height_in = max(height_in, 4.5)  # never a thin strip: X shows it at a fixed height
    plt.rcParams.update({"font.family": _font_family()})
    fig = plt.figure(figsize=(width_in, height_in), dpi=200)
    fig.patch.set_facecolor("#f8faf9")
    y = 1 - top_pad / height_in
    fig.text(0.035, y, heading, fontsize=head_size, fontweight="bold", color=DARK, va="top")
    y -= head_gap / height_in
    num_x, text_x = (0.035, 0.055) if merge else (0.04, 0.075)
    for i, lines in enumerate(wrapped, 1):
        fig.text(num_x, y, f"{i}.", fontsize=size, fontweight="bold", color=DARK, va="top")
        fig.text(text_x, y, "\n".join(lines), fontsize=size, color="#1f2937", va="top", linespacing=1.3)
        y -= (line_in * len(lines) + gap) / height_in
    if not merge:
        fig.text(0.04, 0.28 / height_in, "Kenya Debt Counter \u00b7 kenyadebtcounter.vercel.app",
                 fontsize=10, color="#898781", va="bottom")
    fig.savefig(notes_png, dpi=200, facecolor=fig.get_facecolor())
    plt.close(fig)
    if not merge:
        notes_txt.write_text(heading + ". " + " ".join(f"{i}. {n}" for i, n in enumerate(notes, 1)),
                             encoding="utf-8")
        return png
    notes_txt.unlink(missing_ok=True)
    top, bottom = Image.open(png).convert("RGB"), Image.open(notes_png).convert("RGB")
    if bottom.width != top.width:
        bottom = bottom.resize((top.width, round(bottom.height * top.width / bottom.width)))
    out = Image.new("RGB", (top.width, top.height + bottom.height), "white")
    out.paste(top, (0, 0))
    out.paste(bottom, (0, top.height))
    out.save(png)
    notes_png.unlink(missing_ok=True)
    return png


def notes_picture(png: Path | None) -> tuple[Path, str] | None:
    """The separate notes picture append_notes made for this chart, and its alt
    text (X allows 1,000 characters), or None."""
    if not png:
        return None
    pic = png.with_name(png.stem + "_notes.png")
    txt = png.with_name(png.stem + "_notes.txt")
    if not (pic.exists() and txt.exists()):
        return None
    alt = txt.read_text(encoding="utf-8").strip()
    if len(alt) > 1000:
        alt = alt[:997].rstrip() + "..."
    return pic, alt
