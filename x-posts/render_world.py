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
DSA_LABELS = {
    "debt_to_gdp": ("Public debt to GDP", "public debt", "of GDP"),
    "external_debt_to_gdp": ("External debt to GDP", "external debt", "of GDP"),
    "external_debt_to_exports": ("External debt to exports", "external debt", "of exports"),
    "external_service_to_exports": ("External debt service to exports", "external debt service", "of exports"),
    "external_service_to_revenue": ("External debt service to revenue", "external debt service", "of revenue"),
}


# The Treasury's own debt-service ratios (debt sustainability analysis: 2027
# Medium-Term Debt Management Strategy, Table 9, and 2027 Budget Policy
# Statement, Table 3; 2026 = FY 2025/26). The site's API returns them too (OFFICIAL_DSA in the website's
# src/lib/pv-indicators.ts); these are used only if it does not. Keep in step.
OFFICIAL_DSA = [
    {"key": "external_service_to_exports", "period": "FY2025/26", "value": 18.3, "published": "2026-11",
     "source": "National Treasury, 2027 MTDS (Table 9); 2027 Budget Policy Statement (Table 3)"},
    {"key": "external_service_to_revenue", "period": "FY2025/26", "value": 17.6, "published": "2026-11",
     "source": "National Treasury, 2027 MTDS (Table 9); 2027 Budget Policy Statement (Table 3)"},
]


def gauge_data(data: dict) -> dict:
    """As the site's gauge: the newest present-value debt-to-GDP figure and
    today's limit, plus all five IMF-World Bank debt sustainability indicators
    (three present-value stocks from the Annual Public Debt Report, two
    debt-service ratios for the latest fiscal year), each with its limit."""
    def latest_pv(key):
        # Newest publication first, then the latest year within it.
        rows = sorted([r for r in data.get("pv", []) + OFFICIAL_DSA if r["key"] == key], key=lambda r: (r["published"], r["period"]))
        return rows[-1] if rows else None
    cur = lambda key: ([l for l in data.get("limits", []) if l["key"] == key and l.get("to") is None] or [None])[-1]
    bench, legal = cur("debt_to_gdp"), cur("debt_to_gdp_legal")
    p = latest_pv("debt_to_gdp")
    if not p or not bench:
        raise RuntimeError("no present-value debt figure or limit")
    inds = []
    for key in ("debt_to_gdp", "external_debt_to_gdp", "external_debt_to_exports"):
        r, lim = latest_pv(key), cur(key)
        if r and lim:
            inds.append({"key": key, "value": r["value"], "limit": lim["value"], "period": r["period"].replace("FY", "FY "),
                         "pv": True, "provisional": False})
    years = list(reversed(data.get("years") or []))
    for key in ("external_service_to_exports", "external_service_to_revenue"):
        lim = cur(key)
        off = latest_pv(key)  # the Treasury's own figure first (it leaves out refinancing)
        if off and lim:
            inds.append({"key": key, "value": off["value"], "limit": lim["value"], "period": off["period"].replace("FY", "FY "),
                         "pv": False, "provisional": False})
            continue
        y = next((y for y in years if isinstance(y.get(key), (int, float))), None)
        if y and lim:
            inds.append({"key": key, "value": y[key], "limit": lim["value"], "period": y["fiscal_year"].replace("FY", "FY "),
                         "pv": False, "provisional": key == "external_service_to_exports" and bool(y.get("exports_estimated"))})
    return {"value": p["value"], "period": p["period"].replace("FY", "FY "), "source": p["source"],
            "limit": bench["value"], "by": bench["by"], "legal": legal["value"] if legal else None, "indicators": inds}


def _dial(img: Image.Image, cx: int, cy: int, r: int, wid: int, limit: float, vmax: float, amber_to: float) -> None:
    """Coloured arc (green to the limit, amber, red), drawn at 2x for smooth edges, and the limit tick."""
    SS = 2
    layer = Image.new("RGBA", (img.width * SS, img.height * SS), (0, 0, 0, 0))
    ad = ImageDraw.Draw(layer)
    box = [(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS]
    deg = lambda v: 180 + 180 * min(vmax, max(0.0, v)) / vmax
    for a, b, c in ((0, limit, (22, 163, 74)), (limit, amber_to, (245, 158, 11)), (amber_to, vmax, (220, 38, 38))):
        if b > a:
            ad.arc(box, deg(a), deg(b), fill=c, width=wid * SS)
    layer = layer.resize(img.size, Image.LANCZOS)
    img.paste(layer, (0, 0), layer)
    d = ImageDraw.Draw(img)
    ang = math.pi * (1 - limit / vmax)
    p1 = (cx + (r - wid - 6) * math.cos(ang), cy - (r - wid - 6) * math.sin(ang))
    p2 = (cx + (r + 10) * math.cos(ang), cy - (r + 10) * math.sin(ang))
    d.line([p1, p2], fill=DARK, width=max(3, wid // 7))


def _needle(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int, wid: int, v: float, vmax: float) -> None:
    ang = lambda x: math.pi * (1 - min(vmax, max(0.0, x)) / vmax)
    pt = lambda x, rr: (cx + rr * math.cos(ang(x)), cy - rr * math.sin(ang(x)))
    tip, back = pt(v, r - wid - 10), pt(v + vmax / 2, max(8, r // 15))
    left, right = pt(v + vmax * 0.9, max(6, r // 21)), pt(v - vmax * 0.9, max(6, r // 21))
    d.polygon([tip, left, back, right], fill=DARK)
    k = max(7, r // 15)
    d.ellipse([cx - k, cy - k, cx + k, cy + k], fill=DARK)


def render_gauge(g: dict, face_value: float | None, out_mp4: Path, seconds: float = 12.0) -> Path:
    """Public debt to GDP (present value) on a big dial against its limit; then
    the other IMF-World Bank debt sustainability indicators appear one by one on
    small dials beside it; then how many of the five are above their limits."""
    logos = [load_logo("iea-kenya.png", 80)]
    base = base_frame("KENYA'S DEBT vs ITS LIMITS", SITE, logos)
    inds = g.get("indicators") or [{"key": "debt_to_gdp", "value": g["value"], "limit": g["limit"],
                                    "period": g["period"], "pv": True, "provisional": False}]
    main = next((i for i in inds if i["key"] == "debt_to_gdp"), inds[0])
    others = [i for i in inds if i is not main][:4]
    # Big dial (left)
    bx, by_, br, bw = 330, 410, 185, 36
    _dial(base, bx, by_, br, bw, main["limit"], 100.0, min(100.0, main["limit"] + 15))
    d0 = ImageDraw.Draw(base)
    for v in (0, 100):
        x = bx - (br - bw / 2) if v == 0 else bx + (br - bw / 2)
        d0.text((x, by_ + 22), f"{v}%", font=font("regular", 18), fill=GREY, anchor="mm")
    lang = math.pi * (1 - main["limit"] / 100)
    d0.text((bx + (br + 24) * math.cos(lang), by_ - (br + 24) * math.sin(lang)), f"{main['limit']:g}%",
            font=font("bold", 20), fill=DARK, anchor="mm")
    # Small dials (right, 2 x 2)
    spots = [(800, 250), (1085, 250), (800, 450), (1085, 450)]
    small = []
    for ind, (sx, sy) in zip(others, spots):
        vmax = max(ind["limit"] * 2, ind["value"] * 1.15)
        _dial(base, sx, sy, 78, 17, ind["limit"], vmax, min(vmax, ind["limit"] * 1.25))
        small.append((ind, sx, sy, vmax))
    n_above = sum(1 for i in inds if i["value"] > i["limit"])
    period_flow = next((i["period"] for i in others if not i["pv"]), None)
    note = ("IMF-World Bank limits for a medium-capacity country. Debt ratios in present value"
            + (f"; debt service {period_flow}" if period_flow else "") + "."
            + (" * Exports estimated." if any(i["provisional"] for i in inds) else "")
            + " Source: National Treasury.")
    tmp = Path(tempfile.mkdtemp(prefix="xpost_gauge_"))
    n = int(seconds * FPS)
    for i in range(n):
        t = i / FPS
        im = base.copy()
        d = ImageDraw.Draw(im)
        v = main["value"] * _ease(t / 2.2)
        _needle(d, bx, by_, br, bw, v, 100.0)
        over = main["value"] > main["limit"]
        d.text((bx, by_ + 62), f"{v:.1f}%", font=font("bold", 52), fill=DARK, anchor="mm")
        d.text((bx, by_ + 104), f"Public debt to GDP (present value), {main['period']}", font=font("regular", 21), fill=GREY, anchor="mm")
        d.text((bx, by_ + 134), f"limit {main['limit']:g}%: {'above' if over else 'below'}", font=font("bold", 22),
               fill=_fade((185, 28, 28) if over else (21, 128, 61), t, 1.8), anchor="mm")
        for k, (ind, sx, sy, vmax) in enumerate(small):
            t0 = 2.6 + 0.9 * k
            if t < t0:
                continue
            sv = ind["value"] * _ease((t - t0) / 1.0)
            _needle(d, sx, sy, 78, 17, sv, vmax)
            above = ind["value"] > ind["limit"]
            d.text((sx, sy + 34), f"{sv:.1f}%" + ("*" if ind["provisional"] else ""), font=font("bold", 30),
                   fill=_fade(DARK, t, t0, 0.3), anchor="mm")
            d.text((sx, sy + 62), DSA_LABELS[ind["key"]][0], font=font("regular", 17), fill=_fade(DARK, t, t0, 0.3), anchor="mm")
            d.text((sx, sy + 84), f"limit {ind['limit']:g}%: {'above' if above else 'below'}", font=font("bold", 17),
                   fill=_fade((185, 28, 28) if above else (21, 128, 61), t, t0, 0.3), anchor="mm")
        t_end = 2.6 + 0.9 * len(small) + 0.6
        d.text((W / 2, 588), f"{n_above} of {len(inds)} IMF-World Bank debt sustainability indicators are above their limits",
               font=font("bold", 26), fill=_fade(DARK, t, t_end), anchor="mm")
        d.text((W / 2, 614), note, font=font("regular", 15), fill=_fade(GREY, t, t_end + 0.3), anchor="mm")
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
