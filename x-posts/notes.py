""""How to read this chart" notes for every kind of post.

Each note is a sentence with {placeholders} from post.py's figures. A note whose
figures are not available today is left out, so a note never shows a gap or an
old number. Pictures get the notes under the chart (render_terms.append_notes);
videos cannot carry a picture, so post.py posts the notes as a picture in a
reply under the video.

service, lenders, maturity and terms_real already have their own notes
(render_wed.py, render_fri.py, deflator.py) and are not listed here.
"""
from __future__ import annotations

import re

COUNTER_GROWTH = (
    "The counter starts from the latest official figures (CBK's weekly bulletins and monthly public debt data) and "
    "adds {growth_per_second} every second: an estimate of how fast the debt grows, made from those figures. It never "
    "grows faster than the government's planned net borrowing in the current Budget, so it errs on the low side, "
    "and it is reset each time a new official figure comes out.")
WHAT_COUNTS = (
    "Public debt is everything the national government owes: domestic debt (mainly Treasury bills and bonds sold in "
    "Kenya, {domestic}) and external debt (loans from foreign lenders and Eurobonds, {external}).")

NOTES: dict[str, tuple[str, list[str]]] = {
    "counter": ("How to read this counter", [
        "The big number is Kenya's total public debt in Kenya shillings at the moment shown on screen "
        "({debt_total_full} on {date}). It is an estimate between official releases, not an official figure.",
        COUNTER_GROWTH,
        WHAT_COUNTS,
        "{growth_per_second} a second is about {growth_per_day} a day.",
        "Debt-to-GDP compares the debt with the size of the economy in a year: {debt_to_gdp} means the debt equals "
        "{debt_to_gdp} of everything Kenya produces in a year.",
        "Watch the live figure, the charts and the sources on the site linked in the post.",
    ]),
    "per_person": ("How to read this figure", [
        "Debt per person is the total public debt ({debt_total}) divided by Kenya's population ({population}): "
        "{debt_per_person} for every man, woman and child. It shows the size of the debt, not a bill sent to anyone.",
        COUNTER_GROWTH,
        "The population figure is from KNBS projections and changes each year; the debt changes every second, so "
        "the figure per person keeps rising.",
        "Watch the live figure, the charts and the sources on the site linked in the post.",
    ]),
    "chart": ("How to read this chart", [
        "The lines draw Kenya's public debt year by year since 2003, in KSh trillion: total (green), domestic "
        "(blue) and external (orange). Total = domestic + external.",
        "Today: total {debt_total}, domestic {domestic} ({domestic_share}), external {external} ({external_share}).",
        "External debt is owed in foreign currency, so it is shown in shillings at each month's exchange rate: when "
        "the shilling weakens, external debt in shillings rises even without new borrowing.",
        "The figures are not adjusted for inflation, so a shilling in 2003 counts the same as a shilling today.",
        "Source: Central Bank of Kenya monthly public debt data; today's point is the live counter.",
    ]),
    "terms": ("How to read this chart", [
        "The lines show Kenya's public debt since 2000 in KSh trillion: total (green), domestic (blue) and external "
        "(orange). The shaded bands are the terms of each president.",
        "Net increase is the change in total public debt over each term: Kibaki {kibaki_added} (about "
        "{kibaki_per_year} a year), Uhuru {uhuru_added} (about {uhuru_per_year} a year), Ruto so far {ruto_added} "
        "(about {ruto_per_year} a year).",
        "The numbered dots mark episodes that moved the debt, such as Eurobonds, the SGR loan, COVID-19 and the fall "
        "of the shilling; the list beside the chart explains each one.",
        "The red dashed line continues today's pace to {year_end}: about {projection_year_end}. It is a projection, "
        "not a forecast.",
        "The figures are not adjusted for inflation, so later terms look larger partly because prices are higher. "
        "Debt also rises when the shilling weakens, because external debt is owed in foreign currency.",
    ]),
    "decade": ("How to read this chart", [
        "The bars compare Kenya's public debt in {decade_label} ({decade_then}) with today ({decade_now}): "
        "{decade_times} as much.",
        "Each pair of bars is one measure: total, domestic (owed to lenders in Kenya) and external (owed abroad, "
        "in foreign currency). The paler bar is {decade_label}, the solid bar today.",
        "As a share of the economy (GDP), the debt went from {decade_gdp_then} to {decade_gdp_now}. This is the "
        "better comparison over time, because prices and the economy have also grown.",
        "The shilling amounts are not adjusted for inflation.",
    ]),
    "cbk_week": ("How to read this chart", [
        "Each point is Kenya's domestic debt in one CBK Weekly Bulletin, in KSh billion. The vertical axis does not "
        "start at zero, so small weekly changes are visible.",
        "The latest bulletin shows domestic debt of {cbk_dom} on {cbk_dom_as_at}, {cbk_dom_change} on the week "
        "before.",
        "Domestic debt is mainly Treasury bills and bonds. It moves every week as the government sells new ones and "
        "repays those that fall due.",
        "External debt ({cbk_ext_usd}, {cbk_ext_month}) and total public debt ({cbk_total}, {cbk_total_month}) are "
        "monthly figures, so they lag the weekly domestic figure.",
        "Source: Central Bank of Kenya, Weekly Bulletin, Government Domestic Debt and Public Debt tables.",
    ]),
    "milestone": ("How to read this video", [
        "The counter shows Kenya's public debt now ({debt_total_full}); the bar fills towards the next round "
        "trillion, {milestone_target}.",
        "{milestone_to_go} to go. At today's pace of {growth_per_second} a second, that is {milestone_days} away "
        "(around {milestone_date}).",
        "This is a projection from today's pace, not a forecast: the date moves when CBK publishes new figures or "
        "the pace of borrowing changes.",
        COUNTER_GROWTH,
    ]),
    "milestone_crossed": ("How to read this video", [
        "Kenya's public debt has passed {milestone_passed}: by the counter's estimate, on about "
        "{milestone_passed_date}.",
        "The crossing date is an estimate: the counter adds an estimated rate every second between official "
        "releases. CBK's official figure for that month will confirm it.",
        "At today's pace of {growth_per_second} a second, the next trillion is {milestone_next_days} away.",
        COUNTER_GROWTH,
    ]),
    "interest": ("How to read this video", [
        "The figure is the interest the government pays on its debt every second, from the {interest_fy} Budget: "
        "{interest_year} a year, about {interest_per_second} a second ({interest_per_day} a day).",
        "Interest is the cost of borrowing. It is separate from repaying the loans themselves (principal), which is "
        "usually paid with new borrowing.",
        "The bar compares it with new borrowing, the counter's {growth_per_second} a second. When interest is larger, "
        "{interest_borrowed_share} of each second's interest is in effect borrowed and {interest_from_taxes} comes "
        "from taxes.",
        "The Budget plans a primary {primary_word} of {primary_balance}: the balance before interest. A primary "
        "surplus means taxes cover all other spending, but not the interest.",
        "Source: National Treasury, Annual Borrowing Plan and Budget figures; Kenya Debt Counter.",
    ]),
    "map": ("How to read this video", [
        "The map shades each country by its public debt as a share of its economy (debt-to-GDP) in {imf_year}: "
        "darker means more debt for the size of the economy.",
        "Kenya: {imf_kenya} of GDP, ranked {world_rank} of {world_n} countries in the world (highest first), "
        "{africa_rank} of {africa_n} in Africa and {eac_rank} of {eac_n} in the East African Community.",
        "World average {world_avg}; Africa {africa_avg}.",
        "Source: IMF, World Economic Outlook database. IMF figures can differ a little from the counter's, which "
        "uses CBK debt data and KNBS GDP.",
    ]),
    "gauge": ("How to read this video", [
        "The needle shows the present value (PV) of Kenya's public debt as a share of GDP: {pv_value} in "
        "{pv_period}, {pv_gap} {pv_word} the {pv_limit} limit.",
        "Present value counts cheap loans (long, low-interest loans from the World Bank and others) at less than "
        "their face value, so it is lower than the debt-to-GDP figure on the counter.",
        "{pv_limit} is the IMF-World Bank benchmark for a country like Kenya, and Kenya's own legal debt anchor.",
        "The small gauges are the other IMF-World Bank debt sustainability indicators. {dsa_above_n} of {dsa_n} are "
        "above their limits: {dsa_above}. Below: {dsa_below}.",
        "Source: National Treasury, Medium-Term Debt Management Strategy; IMF-World Bank Debt Sustainability "
        "Analysis.",
    ]),
    "sectors": ("How to read this video", [
        "The bars show what the government spent in {sectors_fy} on each sector of the Budget, then the interest on "
        "the public debt: {sectors_interest}.",
        "Interest was more than the largest sector, {top_sector} ({top_sector_value}), and more than the other "
        "{others_n} sectors combined ({others_combined}).",
        "Interest is paid before any service is delivered: every shilling spent on it is a shilling not spent on "
        "schools, health or roads.",
        "Sources: Controller of Budget, budget implementation reports; National Treasury.",
    ]),
}


def notes_for(style: str, values: dict) -> tuple[str, list[str]] | None:
    """(heading, notes) for this kind of post, with today's figures filled in,
    or None when there are none. Notes missing a figure are left out."""
    if style not in NOTES:
        return None
    heading, raw = NOTES[style]
    out = []
    for n in raw:
        keys = re.findall(r"\{(\w+)\}", n)
        if all(values.get(k) not in (None, "") for k in keys):
            out.append(n.format(**{k: values[k] for k in keys}))
    return (heading, out) if len(out) >= 2 else None
