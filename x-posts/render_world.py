"""
Phase 3 videos, from the same data as the home page's world map and gauge:

  render_map    world -> Africa -> EAC: the map zooms in step by step, with
                Kenya's rank at each level, then the EAC as bars
                (IMF World Economic Outlook, general government gross debt,
                % of GDP, via the site's /api/world/debt-gdp)
  render_gauge  a needle sweeping to Kenya's present-value debt-to-GDP,
                against the 55% limit (site's /api/debt/thresholds)

Local preview:
  python render_world.py map --out map.mp4
  python render_world.py gauge --out gauge.mp4
"""
from __future__ import annotations

import argparse
import json
import math
import re
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

from render_extra import ORANGE, _ease, _encode, _fade
from render_video import DARK, FPS, GREY, H, W, WHITE, base_frame, font, load_logo

SITE = "kenyadebtcounter.vercel.app"
API = "https://kenyadebtcounter.vercel.app/api"
UA = "KenyaDebtCounterBot/1.0 (+https://kenyadebtcounter.vercel.app)"

# The site's colours (HomePanels.tsx): five bands of debt as % of GDP.
BANDS = [30, 60, 90, 120]
RAMP = [(253, 226, 196), (246, 178, 107), (232, 129, 58), (196, 81, 26), (140, 45, 11)]
NO_DATA = (228, 232, 229)
AFRICA = set("DZ AO BJ BW BF BI CV CM CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML "
             "MR MU MA MZ NA NE NG RW ST SN SC SL SO ZA SS SD TZ TG TN UG ZM ZW EH".split())
AFRICA3 = set("DZA AGO BEN BWA BFA BDI CPV CMR CAF TCD COM COG COD CIV DJI EGY GNQ ERI SWZ ETH GAB GMB GHA GIN GNB "
              "KEN LSO LBR LBY MDG MWI MLI MRT MUS MAR MOZ NAM NER NGA RWA STP SEN SYC SLE SOM ZAF SSD SDN TZA TGO "
              "TUN UGA ZMB ZWE".split())
EAC = {"KE": "Kenya", "UG": "Uganda", "TZ": "Tanzania", "RW": "Rwanda", "BI": "Burundi", "SS": "South Sudan",
       "CD": "DR Congo", "SO": "Somalia"}


def fetch(path: str) -> dict:
    req = urllib.request.Request(f"{API}/{path}", headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if not body.get("success"):
        raise RuntimeError(f"/api/{path}: {body.get('error', 'no data')}")
    return body["data"]


def colour(v):
    if v is None:
        return NO_DATA
    b = 0
    while b < len(BANDS) and v >= BANDS[b]:
        b += 1
    return RAMP[b]


def _polys(d: str) -> list[list[tuple[float, float]]]:
    out = []
    for part in re.split(r"[Mm]", d):
        pts = [(float(a), float(b)) for a, b in re.findall(r"(-?[\d.]+),(-?[\d.]+)", part)]
        if len(pts) >= 3:
            out.append(pts)
    return out


def map_stats(data: dict) -> dict:
    """Kenya's rank in the world, Africa and the EAC (highest debt first), as on the site."""
    allc = data.get("all") or []
    ken = next((c for c in allc if c["iso3"] == "KEN"), None)
    if not ken:
        raise RuntimeError("no IMF figure for Kenya")
    world = sorted(allc, key=lambda c: -c["value"])
    africa = [c for c in world if c["iso3"] in AFRICA3]
    eac = sorted([c for c in world if c["code"] in EAC], key=lambda c: -c["value"])
    rank = lambda lst: next(i for i, c in enumerate(lst, 1) if c["iso3"] == "KEN")
    return {"year": data["year"], "kenya": ken["value"], "world_rank": rank(world), "world_n": len(world),
            "africa_rank": rank(africa), "africa_n": len(africa), "africa_top": africa[0],
            "eac_rank": rank(eac), "eac_n": len(eac), "eac": eac,
            "world_avg": data["regions"].get("world"), "africa_avg": data["regions"].get("africa"),
            "ssa_avg": data["regions"].get("ssa")}


def render_map(data: dict, out_mp4: Path, seconds_per_step: float = 4.5) -> Path:
    s = map_stats(data)
    shapes = [(m["code"], m["value"], _polys(m["d"])) for m in data["map"]]
    logos = [load_logo("iea-kenya.png", 80)]
    base = base_frame(f"PUBLIC DEBT AROUND THE WORLD, % OF GDP ({s['year']})", SITE, logos)

    def bbox(codes):
        pts = [p for c, _, ps in shapes if c in codes for poly in ps for p in poly]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)

    views = [(0.0, 20.0, 720.0, 340.0), bbox(AFRICA - {"CV", "MU", "SC", "ST", "KM"}),
             bbox(set(EAC) - {"CD"} | {"ET"})]
    MAP_BOX = (30, 112, 790, 600)  # left area of the frame; the right is the text panel
    pct = lambda v: f"{v:.0f}%" if v is not None else "-"
    steps = [
        ("The world", f"Kenya: {s['kenya']:.1f}% of GDP",
         f"#{s['world_rank']} of {s['world_n']} countries", "highest first",
         f"World average: {pct(s['world_avg'])}"),
        ("Africa", f"Kenya: {s['kenya']:.1f}% of GDP",
         f"#{s['africa_rank']} of {s['africa_n']} in Africa", "highest first",
         f"Africa average: {pct(s['africa_avg'])}. Highest: {s['africa_top']['name']}, {pct(s['africa_top']['value'])}."),
        ("East African Community", f"Kenya: {s['kenya']:.1f}% of GDP",
         f"#{s['eac_rank']} of {s['eac_n']} in the EAC", "highest first",
         f"Sub-Saharan Africa average: {pct(s['ssa_avg'])}"),
    ]
    sps = int(seconds_per_step * FPS)
    zoom = int(1.2 * FPS)
    tmp = Path(tempfile.mkdtemp(prefix="xpost_map_"))
    frame_no = 0
    SS = 2  # supersampling for smooth edges

    def draw_map(view, keep, fade):
        x0, y0, x1, y1 = view
        bw, bh = MAP_BOX[2] - MAP_BOX[0], MAP_BOX[3] - MAP_BOX[1]
        k = min(bw / (x1 - x0), bh / (y1 - y0)) * 0.94
        ox = MAP_BOX[0] + (bw - (x1 - x0) * k) / 2 - x0 * k
        oy = MAP_BOX[1] + (bh - (y1 - y0) * k) / 2 - y0 * k
        layer = Image.new("RGB", ((MAP_BOX[2] - MAP_BOX[0]) * SS, (MAP_BOX[3] - MAP_BOX[1]) * SS), WHITE)
        d = ImageDraw.Draw(layer)
        tr = lambda p: ((ox + p[0] * k - MAP_BOX[0]) * SS, (oy + p[1] * k - MAP_BOX[1]) * SS)
        kenya = []
        for code, v, polys in shapes:
            c = colour(v)
            if keep is not None and code not in keep:
                c = tuple(round(255 + (x - 255) * (1 - 0.8 * fade)) for x in c)
            for poly in polys:
                pts = [tr(p) for p in poly]
                d.polygon(pts, fill=c, outline=WHITE)
                if code == "KE":
                    kenya.append(pts)
        for pts in kenya:
            d.line(pts + [pts[0]], fill=DARK, width=3 * SS)
        return layer.resize((MAP_BOX[2] - MAP_BOX[0], MAP_BOX[3] - MAP_BOX[1]), Image.LANCZOS)

    def panel(im, step, t):
        d = ImageDraw.Draw(im)
        title, l1, l2, l3, l4 = steps[step]
        x = 820
        d.text((x, 150), title, font=font("bold", 34), fill=_fade(DARK, t, 0.1), anchor="la")
        d.text((x, 215), l1, font=font("regular", 28), fill=_fade(DARK, t, 0.3), anchor="la")
        d.text((x, 262), l2, font=font("bold", 40), fill=_fade(ORANGE, t, 0.5), anchor="la")
        d.text((x, 315), l3, font=font("regular", 22), fill=_fade(GREY, t, 0.5), anchor="la")
        y = 370
        for line in _wrap(d, l4, font("regular", 24), W - x - 30):
            d.text((x, y), line, font=font("regular", 24), fill=_fade(DARK, t, 0.9), anchor="la")
            y += 32
        # legend
        y = 500
        labels = ["<30", "30-60", "60-90", "90-120", "120+"]
        for i, (c, lab) in enumerate(zip(RAMP, labels)):
            d.rectangle([x + i * 86, y, x + i * 86 + 80, y + 16], fill=c)
            d.text((x + i * 86 + 40, y + 22), lab, font=font("regular", 17), fill=GREY, anchor="ma")
        d.text((x, y + 50), f"Source: IMF World Economic Outlook, {s['year']}", font=font("regular", 17), fill=GREY)

    keeps = [None, AFRICA, set(EAC)]
    prev_view = views[0]
    for step in range(3):
        for f in range(sps):
            t = f / FPS
            a = _ease(f / zoom) if step else 1.0
            view = tuple(p + (q - p) * a for p, q in zip(prev_view, views[step]))
            im = base.copy()
            im.paste(draw_map(view, keeps[step], a if step else 0), (MAP_BOX[0], MAP_BOX[1]))
            panel(im, step, t)
            im.save(tmp / f"f{frame_no:04d}.png")
            frame_no += 1
        prev_view = views[step]

    # The EAC as bars
    bars = s["eac"]
    vmax = max(c["value"] for c in bars) * 1.15
    for f in range(int(5 * FPS)):
        t = f / FPS
        im = base.copy()
        d = ImageDraw.Draw(im)
        d.text((W / 2, 128), f"The EAC: public debt, % of GDP ({s['year']})", font=font("bold", 32), fill=DARK, anchor="ma")
        top, row = 190, min(44, 380 // len(bars))
        for i, c in enumerate(bars):
            y = top + i * row
            grow = _ease((t - 0.1 * i) / 1.0)
            ke = c["code"] == "KE"
            d.text((330, y + row / 2 - 4), EAC.get(c["code"], c["name"]), font=font("bold" if ke else "regular", 26),
                   fill=DARK, anchor="rm")
            wbar = (W - 520) * c["value"] / vmax * grow
            d.rectangle([350, y + 4, 350 + max(wbar, 2), y + row - 12], fill=ORANGE if ke else (246, 178, 107))
            if grow > 0.95:
                d.text((360 + wbar, y + row / 2 - 4), f"{c['value']:.1f}%", font=font("bold" if ke else "regular", 24),
                       fill=DARK, anchor="lm")
        d.text((W / 2, H - 125), f"Kenya: #{s['eac_rank']} of {s['eac_n']}. Source: IMF World Economic Outlook "
               "(general government gross debt).", font=font("regular", 20), fill=GREY, anchor="mm")
        im.save(tmp / f"f{frame_no:04d}.png")
        frame_no += 1
    return _encode(tmp, Path(out_mp4))


def _wrap(d, text, f, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= max_w:
            cur = t
        else:
            lines.append(cur)
            cur = w
    return lines + [cur]


# ---------------------------------------------------------------- gauge
def gauge_data(data: dict) -> dict:
    """The newest present-value debt-to-GDP figure and today's limit, as the site's gauge."""
    pv = sorted([r for r in data.get("pv", []) if r["key"] == "debt_to_gdp"], key=lambda r: r["published"])
    cur = lambda key: ([l for l in data.get("limits", []) if l["key"] == key and l.get("to") is None] or [None])[-1]
    bench, legal = cur("debt_to_gdp"), cur("debt_to_gdp_legal")
    if not pv or not bench:
        raise RuntimeError("no present-value debt figure or limit")
    p = pv[-1]
    return {"value": p["value"], "period": p["period"].replace("FY", "FY "), "source": p["source"],
            "limit": bench["value"], "by": bench["by"], "legal": legal["value"] if legal else None}


def render_gauge(g: dict, face_value: float | None, out_mp4: Path, seconds: float = 9.0) -> Path:
    logos = [load_logo("iea-kenya.png", 80)]
    base = base_frame("KENYA'S DEBT vs THE SAFE LIMIT", SITE, logos)
    cx, cy, r, wid = W // 2, 362, 212, 40
    vmax = 100.0
    ang = lambda v: math.pi * (1 - min(vmax, max(0.0, v)) / vmax)
    pt = lambda v, rr: (cx + rr * math.cos(ang(v)), cy - rr * math.sin(ang(v)))
    lim = g["limit"]
    over = g["value"] - lim
    SS = 2
    # The static gauge, drawn once at 2x
    arc_img = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    ad = ImageDraw.Draw(arc_img)
    for a, b, c in ((0, lim, (22, 163, 74)), (lim, min(vmax, lim + 15), (245, 158, 11)),
                    (min(vmax, lim + 15), vmax, (220, 38, 38))):
        box = [(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS]
        ad.arc(box, 180 + a * 1.8, 180 + b * 1.8, fill=c, width=wid * SS)
    arc_img = arc_img.resize((W, H), Image.LANCZOS)
    base.paste(arc_img, (0, 0), arc_img)
    d0 = ImageDraw.Draw(base)
    p1, p2 = pt(lim, r - wid - 8), pt(lim, r + 14)
    d0.line([p1, p2], fill=DARK, width=5)
    lx, ly = pt(lim, r + 22)
    d0.text((lx + 8, ly), f"Limit {lim:g}%", font=font("bold", 24), fill=DARK, anchor="lm")
    for v in (0, 100):
        x, y = pt(v, r - wid / 2)
        d0.text((x, y + 24), f"{v}%", font=font("regular", 22), fill=GREY, anchor="mm")
    word = "above" if over >= 0 else "below"
    line1 = f"{abs(over):.1f} points {word} the {lim:g}% limit"
    line2 = (f"{g['by']} for a medium-capacity country"
             + (", and Kenya's legal debt anchor since 2023" if g.get("legal") == lim else ""))
    line3 = ("Present value: cheap concessional loans count for less than their face value."
             + (f" At face value, debt is {face_value:.1f}% of GDP today." if face_value else ""))
    tmp = Path(tempfile.mkdtemp(prefix="xpost_gauge_"))
    n = int(seconds * FPS)
    for i in range(n):
        t = i / FPS
        im = base.copy()
        d = ImageDraw.Draw(im)
        v = g["value"] * _ease(t / 2.5)
        # needle
        tip, back = pt(v, r - wid - 14), pt(v + 50, 14)
        left, right = pt(v + 90, 10), pt(v - 90, 10)
        d.polygon([tip, left, back, right], fill=DARK)
        d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=DARK)
        d.text((cx, cy + 62), f"{v:.1f}% of GDP", font=font("bold", 56), fill=DARK, anchor="mm")
        d.text((cx, cy + 108), f"present value of public debt, {g['period']}", font=font("regular", 24), fill=GREY, anchor="mm")
        col = (220, 38, 38) if over >= 15 else (217, 119, 6) if over >= 0 else (22, 163, 74)
        d.text((cx, cy + 158), line1, font=font("bold", 32), fill=_fade(col, t, 2.6), anchor="mm")
        d.text((cx, cy + 198), line2, font=font("regular", 22), fill=_fade(DARK, t, 3.2), anchor="mm")
        d.text((cx, cy + 228), line3, font=font("regular", 19), fill=_fade(GREY, t, 3.6), anchor="mm")
        im.save(tmp / f"f{i:04d}.png")
    return _encode(tmp, Path(out_mp4))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["map", "gauge"])
    ap.add_argument("--out", default="preview.mp4")
    a = ap.parse_args()
    if a.kind == "map":
        print(render_map(fetch("world/debt-gdp"), Path(a.out)))
    else:
        print(render_gauge(gauge_data(fetch("debt/thresholds")), 72.3, Path(a.out)))
