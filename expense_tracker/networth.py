"""Manually recorded balance snapshots for accounts outside the Santander statements."""
from pathlib import Path

import pandas as pd

from expense_tracker.personal import PERSONAL

COLUMNS = ["date", "account", "type", "balance"]
ACCOUNT_TYPES = ["Cash", "Current account", "Easy access saver", "Regular saver",
                 "Everyday saver", "Cash ISA", "Stocks & Shares ISA", "Investments", "Pension", "Other"]
PENSION = "Pension"  # shown separately, as it can't be spent yet
STATEMENT_ACCOUNT = PERSONAL["statement_account"]


def load_snapshots(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=COLUMNS).astype({"balance": float})
    df = pd.read_csv(path, parse_dates=["date"])
    return df[COLUMNS]


def save_snapshots(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(exist_ok=True)
    clean = df.dropna(subset=["date", "account", "balance"]).copy()
    clean["date"] = pd.to_datetime(clean["date"]).dt.date
    clean["type"] = clean["type"].fillna("Other")
    clean.sort_values(["date", "account"]).to_csv(path, index=False, columns=COLUMNS)


def parse_balance(text):
    """A typed balance such as "£1,200.50", "0" or "-35"; None if it is blank or unreadable."""
    cleaned = "" if text is None else str(text).replace("£", "").replace(",", "").strip()
    value = pd.to_numeric(cleaned, errors="coerce") if cleaned else float("nan")
    return None if pd.isna(value) else float(value)


def add_balances(snapshots: pd.DataFrame, entries: pd.DataFrame) -> pd.DataFrame:
    """Add balances, replacing any already recorded for the same account and day."""
    frames = [f for f in (snapshots, entries) if not f.empty]
    if not frames:
        return snapshots
    both = pd.concat(frames, ignore_index=True)
    both["date"] = pd.to_datetime(both["date"])
    return both.drop_duplicates(["date", "account"], keep="last", ignore_index=True)


def statement_snapshots(transactions: pd.DataFrame) -> pd.DataFrame:
    """End-of-day Santander balance taken from the parsed statements."""
    if transactions.empty:
        return pd.DataFrame(columns=COLUMNS)
    daily = transactions.sort_values("date", kind="stable").groupby("date", as_index=False).last()
    return pd.DataFrame({"date": daily["date"], "account": STATEMENT_ACCOUNT,
                         "type": "Current account", "balance": daily["balance"]})


def balance_history(snapshots: pd.DataFrame) -> pd.DataFrame:
    """Daily balance per account, carrying each account's last known balance forward."""
    if snapshots.empty:
        return pd.DataFrame()
    snaps = snapshots.assign(date=pd.to_datetime(snapshots["date"]))
    wide = (snaps.groupby(["date", "account"])["balance"].last().unstack("account"))
    wide = wide.reindex(pd.date_range(wide.index.min(), pd.Timestamp.today().normalize()))
    return wide.ffill().fillna(0.0)


def latest_balances(snapshots: pd.DataFrame) -> pd.DataFrame:
    if snapshots.empty:
        return pd.DataFrame(columns=COLUMNS)
    snaps = snapshots.assign(date=pd.to_datetime(snapshots["date"])).sort_values("date", kind="stable")
    return snaps.groupby("account", as_index=False).last()[COLUMNS]


RESOLUTIONS = {"Monthly": "M", "Weekly": "W", "Daily": None}


def resample_history(history: pd.DataFrame, resolution: str) -> pd.DataFrame:
    """Take the last balance in each period (the latest value is kept for the current period)."""
    rule = RESOLUTIONS[resolution]
    if history.empty or rule is None:
        return history
    out = history.groupby(history.index.to_period(rule)).last()
    out.index = out.index.to_timestamp() if rule == "W" else out.index.strftime("%b %Y")
    return out


def _as_of(snapshots: pd.DataFrame, when: pd.Timestamp) -> pd.Series:
    snaps = snapshots.assign(date=pd.to_datetime(snapshots["date"]))
    snaps = snaps[snaps["date"] <= when].sort_values("date", kind="stable")
    return snaps.groupby("account")["balance"].last()


def monthly_change(snapshots: pd.DataFrame, today=None) -> pd.DataFrame:
    """Latest balance vs the balance a month earlier; 'previous' is NaN for accounts that are newer."""
    latest = latest_balances(snapshots)
    if latest.empty:
        return pd.DataFrame(columns=["account", "balance", "previous", "change", "change_pct"])
    today = pd.Timestamp(today) if today is not None else pd.Timestamp.today().normalize()
    prior = _as_of(snapshots, today - pd.DateOffset(months=1))
    out = latest[["account", "balance"]].copy()
    out["previous"] = out["account"].map(prior)
    out["change"] = out["balance"] - out["previous"]
    out["change_pct"] = (out["change"] / out["previous"].where(out["previous"] > 0)) * 100
    return out


def total_change(changes: pd.DataFrame):
    """Like-for-like change across accounts that existed a month ago: (change, pct, newer account count)."""
    known = changes.dropna(subset=["previous"])
    change = known["change"].sum()
    base = known["previous"].sum()
    pct = change / base * 100 if base > 0 else None
    return change, pct, len(changes) - len(known)


def growth_summary(snapshots: pd.DataFrame) -> pd.DataFrame:
    """Balance change from each account's first to latest recorded balance (includes any deposits)."""
    if snapshots.empty:
        return pd.DataFrame(columns=["account", "since", "first", "balance", "change", "change_pct"])
    snaps = snapshots.assign(date=pd.to_datetime(snapshots["date"])).sort_values("date", kind="stable")
    g = snaps.groupby("account")
    out = pd.DataFrame({"since": g["date"].first(), "first": g["balance"].first(),
                        "balance": g["balance"].last(), "n": g["balance"].count()}).reset_index()
    out["change"] = (out["balance"] - out["first"]).where(out["n"] > 1)
    out["change_pct"] = out["change"] / out["first"].where(out["first"] > 0) * 100
    return out.drop(columns="n")


def load_rates(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame({"account": pd.Series(dtype=str), "rate": pd.Series(dtype=float)})
    return pd.read_csv(path)[["account", "rate"]]


def save_rates(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(exist_ok=True)
    df.dropna(subset=["account", "rate"]).to_csv(path, index=False, columns=["account", "rate"])


def estimated_interest(latest: pd.DataFrame, rates: pd.DataFrame) -> pd.DataFrame:
    """Yearly interest/growth estimate: current balance x annual rate (%)."""
    out = latest[["account", "balance"]].merge(rates, on="account", how="left")
    out["per_year"] = out["balance"].clip(lower=0) * out["rate"] / 100
    out["per_month"] = out["per_year"] / 12
    return out
