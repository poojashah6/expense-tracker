"""Income / outcome totals grouped by month, year or overall."""
import re

import pandas as pd

from expense_tracker.personal import PERSONAL


def tax_year_label(dates: pd.Series) -> pd.Series:
    """UK tax year runs 6 April to 5 April, e.g. 2026/27."""
    start = dates.dt.year - ((dates.dt.month < 4) | ((dates.dt.month == 4) & (dates.dt.day < 6))).astype(int)
    return start.astype(str) + "/" + ((start + 1) % 100).astype(str).str.zfill(2)


def period_labels(dates: pd.Series, period: str) -> pd.Series:
    if period == "Month":
        return dates.dt.to_period("M").astype(str)
    if period == "Year":
        return dates.dt.year.astype(str)
    if period == "Tax year":
        return tax_year_label(dates)
    return pd.Series("Total", index=dates.index)


def income_outcome(df: pd.DataFrame, period: str) -> pd.DataFrame:
    """One row per period with Income, Outcome and Net columns."""
    if df.empty:
        return pd.DataFrame(columns=["period", "Income", "Outcome", "Net"])
    label = period_labels(df["date"], period)
    sums = (df.assign(period=label).pivot_table(index="period", columns="type", values="amount",
                                                aggfunc="sum", fill_value=0.0))
    out = pd.DataFrame({"Income": sums.get("in", 0.0), "Outcome": sums.get("out", 0.0)}, index=sums.index)
    out["Net"] = out["Income"] - out["Outcome"]
    return out.sort_index().reset_index()


def compare_periods(df, period):
    """(rows in `period`, matching rows in the one before). The second is None if there's no fair comparison.

    If the data stops part way through `period`, only the same part of the one before is used.
    """
    previous = period - 1
    now = df[(df["date"] >= period.start_time) & (df["date"] <= period.end_time)]
    if df["date"].min() > previous.start_time + pd.Timedelta(days=14):
        return now, None
    before = df[(df["date"] >= previous.start_time) & (df["date"] <= previous.end_time)]
    if period == df["date"].max().to_period(period.freq):
        last = df["date"].max()
        if period.freqstr.startswith("M"):
            before = before[before["date"].dt.day <= last.day] if last.day < last.days_in_month else before
        else:
            md = before["date"].dt.month * 100 + before["date"].dt.day
            before = before[md <= last.month * 100 + last.day]
    return now, before


def top_categories(df, n=7):
    """Spending by category, biggest first, with the small ones added together."""
    spent = df[df["type"] == "out"].groupby("category", as_index=False)["amount"].sum()
    spent = spent[spent["amount"] > 0].sort_values("amount", ascending=False, ignore_index=True)
    if len(spent) > n + 1:
        rest = pd.DataFrame({"category": ["Everything else"], "amount": [spent["amount"][n:].sum()]})
        spent = pd.concat([spent[:n], rest], ignore_index=True)
    return spent


def category_changes(now, before, n=5):
    """The categories whose spending moved most, as category and change."""
    def spent(df):
        return df[df["type"] == "out"].groupby("category")["amount"].sum()

    change = spent(now).sub(spent(before), fill_value=0)
    change = change[change.abs() >= 1]
    return change[change.abs().sort_values(ascending=False).index][:n].rename("change").reset_index()


def sheet_rows(df):
    """One spreadsheet row per transaction, newest first, with money in and out in separate columns."""
    return pd.DataFrame({
        "Date": df["date"], "Description": df["description"], "Category": df["category"],
        "Money in": df["amount"].where(df["type"] == "in"),
        "Money out": df["amount"].where(df["type"] == "out"),
        "Balance": df["balance"]}).iloc[::-1].reset_index(drop=True)


MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# Categories shown as one row per company in the monthly grid.
SPLIT_BY_COMPANY = {"Subscriptions", "Insurance", "Phone & Utilities", "Car Finance"}

# Tidy names for companies whose statement text varies; others use the name on the statement.
# Your own are added from data/personal_rules.json.
COMPANY_NAMES = {**PERSONAL["company_names"],
                 "SPOTIFY": "Spotify", "NETFLIX": "Netflix", "DISNEY": "Disney Plus", "LEBARA": "Lebara",
                 "MY O2": "O2", "APPLE.COM": "Apple", "SKY CINE": "NOW TV", "HBO": "NOW TV",
                 "GOSKIPPY": "GoSkippy", "PRIMEVIDEO": "Amazon Prime", "PRIME VIDEO": "Amazon Prime",
                 "AMAZON PRIME": "Amazon Prime"}


def company_name(description):
    """Company from a statement line, e.g. 'DIRECT DEBIT PAYMENT TO O2 REF D1, MANDATE NO 2' -> 'O2'."""
    for keyword, name in COMPANY_NAMES.items():
        if keyword in description.upper():
            return name
    match = re.search(r"(?:PAYMENT TO|CREDIT FROM) (.+?)(?: REF(?:ERENCE)?\b| ON \d|,|$)", description, re.IGNORECASE)
    # Card statements read "Company*code, Town".
    name = match.group(1) if match else re.split(r"[*,]", description)[0]
    return name.strip().title()


def monthly_grid(df, year, non_spending=()):
    """Categories (or companies, see SPLIT_BY_COMPANY) down the side, months of `year` across the top.

    Returns the table and a matching list saying what kind of row each one is. Months without any
    transactions are blank. Categories in `non_spending` are listed last and left out of the totals.
    """
    data = df[df["date"].dt.year == year]
    active = [m in set(data["date"].dt.month) for m in range(1, 13)]
    internal = data["category"].isin(non_spending)
    rows, kinds = [], []

    def add(label, values, kind):
        rows.append([label, *values, values.sum()])
        kinds.append(kind)

    def heading(label):
        rows.append([label] + [float("nan")] * 13)
        kinds.append("heading")

    def by_category(part):
        label = part["category"].copy()
        split = label.isin(SPLIT_BY_COMPANY)
        if "edited" in part:  # rows you named yourself keep that name
            split &= ~part["edited"].astype(bool)
        label[split] = part.loc[split, "description"].map(company_name)
        label[split & (part["type"] == "in")] += " refund"
        part = part.assign(label=label, month=part["date"].dt.month)
        table = part.pivot_table(index="label", columns="month", values="amount",
                                 aggfunc="sum").reindex(columns=range(1, 13))
        return table.sort_index(key=lambda names: names.str.lower())

    totals = {}
    for side, label in (("in", "Income"), ("out", "Outcome")):
        table = by_category(data[~internal & (data["type"] == side)])
        heading(label)
        for category, values in table.iterrows():
            add(category, values, label.lower())
        totals[side] = table.sum().where(active)
        add(f"Total {label.lower()}", totals[side], f"{label.lower()} total")
    add("Left over", totals["in"] - totals["out"], "left over")

    if internal.any():
        heading("Not counted")
        for side in ("in", "out"):
            for category, values in by_category(data[internal & (data["type"] == side)]).iterrows():
                add(f"{category} ({side})", values, "not counted")
    return pd.DataFrame(rows, columns=["", *MONTHS, "Total"]), kinds


def missing_statements(issued, today):
    """Months with no card statement, from the first one loaded until now.

    Statements come out around the 9th to 14th, so this month only counts from the 15th.
    """
    have = {d.to_period("M") for d in issued}
    if not have:
        return []
    last = today.to_period("M") - int(today.day < 15)
    return [m for m in pd.period_range(min(have), last, freq="M") if m not in have]
