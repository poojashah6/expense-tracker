"""Parse Santander UK PDF statements into a DataFrame, and hand Barclaycard ones to their own parser."""
import re
from datetime import date
from typing import IO, Union

import pandas as pd

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}

MONEY = r"-?[\d,]+\.\d{2}"
DATE = r"(\d{1,2})(?:st|nd|rd|th) ([A-Z][a-z]{2})"
START_RE = re.compile(rf"Your transactions\s+{DATE} (\d{{4}}) to")
LINE_RE = re.compile(rf"^{DATE}\s*(.*)$")
AMOUNTS_RE = re.compile(rf"^(.*?)\s*({MONEY})\s+({MONEY})$")
BALANCE_ONLY_RE = re.compile(rf"^(.*?)\s*({MONEY})$")

BANK_ACCOUNT = "Santander"
COLUMNS = ["date", "description", "amount", "balance", "type"]

# Online-banking "Transactions" export: newest first, one £ amount column plus a £ balance.
HISTORY_HEADER_RE = re.compile(r"Transaction date:.*\n.*\n?Date Description Money In Money Out Balance")
HISTORY_LINE_RE = re.compile(r"^(\d{2}/\d{2}/\d{4})\s*(.*)$")
HISTORY_MONEY_RE = re.compile(r"£\s*(-?[\d,]+\.\d{2})")
HISTORY_SKIP_RE = re.compile(
    r"^(Santander$|Online Banking$|Transactions$|Transaction date:|Account number:|Date Description|Page \d+ of)")
INCOMING_HINTS = ("RECEIPT", "CREDIT", "FROM ", "INTEREST", "CASHBACK", "PAID IN", "DEPOSIT")


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def parse_history_text(text: str) -> pd.DataFrame:
    """Parse the online-banking transaction export, returned oldest first.

    Money in/out comes from the balance change against the next older row. The oldest row has
    nothing to compare with, so it is guessed from its description.
    """
    rows = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or HISTORY_SKIP_RE.match(line):
            continue
        m = HISTORY_LINE_RE.match(line)
        if m:
            rest = m.group(2)
            first_money = HISTORY_MONEY_RE.search(rest)
            desc = rest[:first_money.start()] if first_money else rest
            # "INTEREST PAID AFTER TAX 0.00 £ 12.34" leaves a stray 0.00 before the first £
            desc = re.sub(r"\s+\d+\.\d{2}\s*$", "", desc).strip()
            rows.append({"date": pd.to_datetime(m.group(1), dayfirst=True), "description": desc,
                         "money": [_num(x) for x in HISTORY_MONEY_RE.findall(rest)]})
        elif rows:
            rows[-1]["description"] += " " + line
            rows[-1]["money"] += [_num(x) for x in HISTORY_MONEY_RE.findall(line)]
    rows = [r for r in rows if len(r["money"]) >= 2]
    if not rows:
        raise ValueError("No transactions found in the transaction export.")

    out = []
    for i, r in enumerate(rows):
        amount, balance = r["money"][0], r["money"][1]
        if i + 1 < len(rows):
            kind = "in" if balance > rows[i + 1]["money"][1] else "out"
        else:
            kind = "in" if any(h in r["description"].upper() for h in INCOMING_HINTS) else "out"
        out.append({"date": r["date"], "description": re.sub(r"\s+", " ", r["description"]).strip(),
                    "amount": amount, "balance": balance, "type": kind})
    return pd.DataFrame(out[::-1], columns=COLUMNS)


def parse_text(text: str) -> pd.DataFrame:
    """Parse statement text. Money in/out is derived from balance changes."""
    if not START_RE.search(text) and HISTORY_HEADER_RE.search(text):
        return parse_history_text(text)
    m = START_RE.search(text)
    if not m:
        raise ValueError("No 'Your transactions' section found; unsupported statement layout.")
    year = int(m.group(3))
    prev_month = MONTHS[m.group(2).lower()]
    rest_of_text = text[m.end():]
    body = rest_of_text.split("\n", 1)[1] if "\n" in rest_of_text else ""

    rows = []
    opening = None
    buffer = []
    open_row = None  # dated line with no description of its own; text around it belongs to it

    for raw in body.splitlines():
        line = raw.strip()
        if not line:
            continue
        dm = LINE_RE.match(line)
        if not dm:
            if open_row is not None:
                open_row["description"] += " " + line
            else:
                buffer.append(line)
            continue

        day, mon, rest = int(dm.group(1)), MONTHS[dm.group(2).lower()], dm.group(3)
        if mon < prev_month:
            year += 1
        prev_month = mon
        d = date(year, mon, day)

        if rest.startswith("Balance brought forward"):
            opening = _num(BALANCE_ONLY_RE.match(rest).group(2))
            continue
        if rest.startswith("Balance carried forward"):
            break

        am = AMOUNTS_RE.match(rest)
        if not am:
            buffer.append(line)
            continue
        desc, amount, balance = am.group(1).strip(), _num(am.group(2)), _num(am.group(3))
        open_row = None
        if desc:
            if buffer and rows:
                rows[-1]["description"] += " " + " ".join(buffer)
            buffer = []
        else:
            desc = " ".join(buffer)
            buffer = []
        row = {"date": d, "description": desc, "amount": abs(amount), "balance": balance}
        if not am.group(1).strip():
            open_row = row
        rows.append(row)

    prev = opening
    for r in rows:
        r["type"] = "out" if prev is None or r["balance"] < prev else "in"
        prev = r["balance"]

    df = pd.DataFrame(rows, columns=COLUMNS)
    df["description"] = df["description"].str.replace(r"\s+", " ", regex=True).str.strip()
    df["date"] = pd.to_datetime(df["date"])
    return df


def parse_pdf(source: Union[str, IO[bytes]]) -> pd.DataFrame:
    import pdfplumber

    with pdfplumber.open(source) as pdf:
        from expense_tracker.barclaycard import AnnualSummary, is_barclaycard, parse_barclaycard

        first = pdf.pages[0].extract_text() or ""
        if "barclaycard.co.uk" in first and "annual statement" in first:
            raise AnnualSummary("This is a yearly summary.")
        if is_barclaycard(first):
            # Transactions run down the left half of the page, then the right half.
            halves = [p.crop((x0, 0, x1, p.height)).extract_text() or ""
                      for p in pdf.pages[1:] for x0, x1 in ((0, p.width / 2), (p.width / 2, p.width))]
            return parse_barclaycard(first, halves)
        text = "\n".join([first] + [(p.extract_text() or "") for p in pdf.pages[1:]])
    return parse_text(text).assign(account=BANK_ACCOUNT)


def merge_statements(frames: list) -> pd.DataFrame:
    """Combine statements that may overlap.

    Overlapping statements describe the same payment slightly differently, so rows are matched
    on date, amount and running balance. The longest statement is the reference. Rows repeated
    inside a single statement are real (e.g. the same transfer out and back) and are kept.
    """
    seen, kept = set(), []
    for f in sorted(frames, key=len, reverse=True):
        keys = list(zip(f["date"], f["amount"].round(2), f["balance"].round(2)))
        kept.append(f[[k not in seen for k in keys]])
        seen.update(keys)
    return pd.concat(kept, ignore_index=True)


def combine_accounts(frames: list) -> pd.DataFrame:
    """Merge bank statements by balance, and card statements (which have none) by statement date."""
    bank = [f for f in frames if "statement" not in f]
    cards = {f["statement"].iloc[0]: f for f in frames if "statement" in f and not f.empty}
    parts = ([merge_statements(bank)] if bank else []) + list(cards.values())
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
