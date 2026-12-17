"""Your own changes to the sheet: transactions moved to another row, and rows you add by hand."""
from pathlib import Path

import pandas as pd

from expense_tracker.categories import CARD_RULES, NON_SPENDING, RULES, tidy_name
from expense_tracker.summary import MONTHS

# Categories that say little about what a payment was for, so they are worth checking.
UNSURE = {"Transfers", "Deposits", "Other"}
# Rows where money coming in is real income, not somebody paying you back.
INCOME_ROWS = {"Salary", "Interest & Cashback", "Deposits", "Transfers", "Other"}
ROW_COLUMNS = ["year", "month", "row", "type", "amount"]


def transaction_keys(df: pd.DataFrame) -> pd.Series:
    """Identifies a transaction the same way statements are de-duplicated (date, amount, balance)."""
    last = df["balance"].map("{:.2f}".format)
    if "ref" in df:  # card rows have no balance, so they carry their own reference
        last = df["ref"].fillna(last)
    return (df["date"].dt.strftime("%Y-%m-%d") + "|" + df["type"] + "|"
            + df["amount"].map("{:.2f}".format) + "|" + last)


def load_overrides(path: Path) -> dict:
    if not path.exists():
        return {}
    return dict(pd.read_csv(path, dtype=str).dropna()[["key", "row"]].itertuples(index=False, name=None))


def save_overrides(path: Path, changes: dict) -> None:
    """Merge {key: row name} into the file; an empty name puts the transaction back to automatic."""
    merged = {**load_overrides(path), **changes}
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([(k, v) for k, v in merged.items() if v], columns=["key", "row"]).to_csv(path, index=False)


def load_row_names(path: Path) -> list:
    """Names you added to the dropdown, one per line."""
    return [n for n in path.read_text().splitlines() if n.strip()] if path.exists() else []


def save_row_name(path: Path, name: str, existing=()) -> str:
    """Remember a new dropdown name. Returns the existing spelling if it is already there."""
    name = tidy_name(" ".join(name.split()))
    for known in [*existing, *load_row_names(path)]:
        if known.lower() == name.lower():
            return known
    if name:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([*load_row_names(path), name]) + "\n")
    return name


def apply_overrides(df: pd.DataFrame, overrides: dict) -> pd.DataFrame:
    chosen = transaction_keys(df).map({key: tidy_name(name) for key, name in overrides.items()})
    return df.assign(category=chosen.fillna(df["category"]), edited=chosen.notna())


def count_paid_back(df: pd.DataFrame) -> pd.DataFrame:
    """Money in that you put on a spending row is somebody paying you back, so it reduces that row.

    Use this after transaction_keys, which needs the original type and amount.
    """
    spending = {c for c, _ in RULES + CARD_RULES} | set(df.loc[df["type"] == "out", "category"])
    spending -= INCOME_ROWS | NON_SPENDING
    back = (df["type"] == "in") & df["edited"].astype(bool) & df["category"].isin(spending)
    return df.assign(type=df["type"].mask(back, "out"), amount=df["amount"].mask(back, -df["amount"]),
                     description=df["description"].mask(back, df["description"] + " (paid back)"))


def load_added_rows(path: Path) -> pd.DataFrame:
    return pd.read_csv(path) if path.exists() else pd.DataFrame(columns=ROW_COLUMNS)


def added_rows_grid(added: pd.DataFrame, year: int) -> pd.DataFrame:
    """The added rows of one year as an editable table: name, type, then a column per month."""
    data = added[added["year"] == year]
    if data.empty:
        return pd.DataFrame({"Row": pd.Series(dtype=str), "Type": pd.Series(dtype=str),
                             **{m: pd.Series(dtype=float) for m in MONTHS}})
    grid = data.pivot_table(index=["row", "type"], columns="month", values="amount", aggfunc="sum")
    grid = grid.reindex(columns=range(1, 13)).astype(float).set_axis(MONTHS, axis=1).reset_index()
    grid["type"] = grid["type"].map({"in": "Income", "out": "Outcome"})
    return grid.rename(columns={"row": "Row", "type": "Type"})


def _amount(value) -> float:
    """A typed amount such as "£1,200.50"; anything empty or unreadable is 0."""
    number = pd.to_numeric(str(value).replace("£", "").replace(",", "").strip(), errors="coerce")
    return 0.0 if pd.isna(number) else float(number)


def save_added_rows(path: Path, grid: pd.DataFrame, year: int) -> int:
    """Replace one year's added rows. Returns how many rows were skipped for lacking a name or amount."""
    added = load_added_rows(path)
    records, skipped = [], 0
    for _, line in grid.iterrows():
        name = "" if pd.isna(line["Row"]) else str(line["Row"]).strip()
        amounts = {i: _amount(line[m]) for i, m in enumerate(MONTHS, 1) if _amount(line[m])}
        if not name or not amounts:
            skipped += 1
            continue
        kind = "in" if line["Type"] == "Income" else "out"
        records += [(year, month, name, kind, amount) for month, amount in amounts.items()]
    kept = list(added.loc[added["year"] != year, ROW_COLUMNS].itertuples(index=False, name=None))
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(kept + records, columns=ROW_COLUMNS).to_csv(path, index=False)
    return skipped


def with_added_rows(df: pd.DataFrame, added: pd.DataFrame) -> pd.DataFrame:
    """Add the hand-entered amounts as transactions on the first of their month (no bank balance)."""
    if added.empty:
        return df
    extra = pd.DataFrame({
        "date": pd.to_datetime(dict(year=added["year"], month=added["month"], day=1)),
        "description": added["row"].astype(str), "category": added["row"].astype(str),
        "type": added["type"], "amount": added["amount"].astype(float),
        "balance": float("nan"), "edited": True, "source": "Added by you"})
    return pd.concat([df, extra], ignore_index=True).sort_values("date", kind="stable", ignore_index=True)
