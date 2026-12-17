"""Parse Barclaycard PDF credit card statements.

Purchases, interest and fees become "out" rows dated when they happened. Refunds are negative "out"
rows, so they reduce spending rather than count as income. Payments towards the card are left out:
they come from the bank account, whose statement already lists them.
"""
import re

import pandas as pd

from expense_tracker.parser import MONTHS

ACCOUNT = "Barclaycard"
AMOUNT = r"(?P<sign>[-−+]?)\s?£\s?(?P<minus>[-−]?)(?P<amount>[\d,]+\.\d{2})\s?(?P<credit>CR|[-−])?"
# The contactless symbol on the statement is extracted as a lone "e" before the amount.
ROW_RE = re.compile(rf"^(?P<day>\d{{2}}) (?P<month>[A-Z][a-z]{{2}}) (?:(?P<ref>\d{{3}}) )?(?P<desc>.+?)"
                    rf"(?: e)? {AMOUNT}$")
TOTAL_RE = re.compile(rf"^(?P<label>[A-Z][A-Za-z,'’ ]+?):? {AMOUNT}$")
ISSUED_RE = re.compile(r"(?:issued on |^)(\d{1,2}) ([A-Z][a-z]+) (\d{4})$", re.MULTILINE)
CARD_RE = re.compile(r"^Number [\d ]*?(\d{4})$", re.MULTILINE)
HOLDER_RE = re.compile(r"^(.+?) reference: (\d{3})$")
SECTIONS = {"payments towards your account": "payments", "how you've used your card": "card",
            "promotional transactions": "promotional", "interest and charges": "charges"}


class AnnualSummary(ValueError):
    """A yearly summary, which repeats what the monthly statements already say."""


def is_barclaycard(first_page: str) -> bool:
    return "barclaycard.co.uk" in first_page and "Your previous balance" in first_page


def _amount(m) -> float:
    value = float(m["amount"].replace(",", ""))
    return -value if m["sign"] in ("-", "−") or m["minus"] or m["credit"] else value


def parse_barclaycard(first_page: str, columns: list) -> pd.DataFrame:
    """`columns` is the text of each half page after the first, in reading order."""
    issued = ISSUED_RE.search(first_page)
    if not issued:
        raise ValueError("Couldn't find the date of this Barclaycard statement.")
    issue_month, issue_year = MONTHS[issued[2][:3].lower()], int(issued[3])
    card = CARD_RE.search(first_page)
    statement = f"{card[1] if card else 'card'}-{issue_year}-{issue_month:02d}-{int(issued[1]):02d}"

    rows, totals, holders = [], {}, {}
    section, started, finished = None, False, False
    for column in columns:
        last = None  # the row that a wrapped description line belongs to
        for line in (raw.strip() for raw in column.splitlines()):
            if line == "Your transactions":
                started = True
            if not started or finished or not line or line.startswith("Page "):
                continue
            if line == "Ways to pay":
                break
            row = ROW_RE.match(line)
            total = None if row else TOTAL_RE.match(line)
            holder = HOLDER_RE.match(line)
            if row and section:
                month = MONTHS[row["month"].lower()]
                year = issue_year - (month > issue_month)
                last = {"date": pd.Timestamp(year, month, int(row["day"])), "description": row["desc"],
                        "amount": _amount(row), "section": section, "holder": row["ref"]}
                rows.append(last)
            elif total:
                label = total["label"].lower().replace("’", "'")
                last = None
                if label in SECTIONS:
                    section = SECTIONS[label]
                    totals[section] = _amount(total)
                elif label in ("your previous balance", "your new balance"):
                    totals[label] = _amount(total)
                    finished = label == "your new balance"
            elif holder:
                holders[holder[2]] = holder[1]
            elif last is not None:
                last["description"] += " " + line
                last = None

    if "card" not in totals or "your new balance" not in totals:
        raise ValueError("Couldn't find the transactions in this Barclaycard statement.")
    for name in SECTIONS.values():
        found = sum(r["amount"] for r in rows if r["section"] == name)
        # Payments may be printed with or without a minus sign.
        if abs(abs(found) - abs(totals.get(name, 0.0))) > 0.005:
            raise ValueError(f"The {name} rows add up to £{found:,.2f}, but the statement says "
                             f"£{totals.get(name, 0.0):,.2f}.")
    spent = sum(totals.get(name, 0.0) for name in ("card", "promotional", "charges"))
    expected = totals.get("your previous balance", 0.0) - abs(totals.get("payments", 0.0)) + spent
    if abs(expected - totals["your new balance"]) > 0.005:
        raise ValueError(f"The statement should end at £{expected:,.2f}, but says "
                         f"£{totals['your new balance']:,.2f}.")

    main_holder = min(holders, default=None)
    out = []
    for r in rows:
        if r["section"] == "payments":
            if "payment" in r["description"].lower():
                continue
            r["amount"] = -abs(r["amount"])  # a refund listed among the payments
        if r["holder"] in holders and r["holder"] != main_holder:
            r["description"] += f" ({holders[r['holder']]})"
        out.append({"date": r["date"], "description": re.sub(r"\s+", " ", r["description"]),
                    "amount": r["amount"], "balance": float("nan"), "type": "out", "account": ACCOUNT,
                    "statement": statement, "ref": f"{statement}-{len(out) + 1}"})
    return pd.DataFrame(out, columns=["date", "description", "amount", "balance", "type", "account",
                                      "statement", "ref"])
