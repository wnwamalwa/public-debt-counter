"""Budget figures the X posts need that no API provides. Update each year.

BUDGET_BALANCE: the National Treasury's Annual Borrowing Plan, Table 2, for
the fiscal year starting 1 July of the key's year: the interest bill, the
primary balance (revenue minus all spending other than interest; a surplus is
positive) and the deficit to be borrowed (= interest - primary surplus).
The same figures as BUDGET_BALANCE on the website (src/lib/budget-context.ts).
Update each June-August when the new Annual Borrowing Plan is out.
"""
from __future__ import annotations

from datetime import date

BUDGET_BALANCE = {
    2026: {"interest": 1_254_238e6, "primary_balance": 109_047e6, "deficit": 1_145_191e6,
           "label": "Annual Borrowing Plan FY 2026/27, Table 2"},
}


def current(today: date) -> tuple[str, dict] | None:
    """The fiscal year label and figures for today's fiscal year (or the latest
    one entered, if this year's is not in yet)."""
    fy = today.year if today.month >= 7 else today.year - 1
    if not BUDGET_BALANCE:
        return None
    key = fy if fy in BUDGET_BALANCE else max(BUDGET_BALANCE)
    return f"FY {key}/{(key + 1) % 100:02d}", BUDGET_BALANCE[key]
