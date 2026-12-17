import pandas as pd

from expense_tracker.adjustments import (added_rows_grid, apply_overrides, load_added_rows, load_overrides,
                                         save_added_rows, save_overrides, transaction_keys, with_added_rows)
from expense_tracker.summary import monthly_grid

DF = pd.DataFrame({
    "date": pd.to_datetime(["2026-01-10", "2026-01-11"]), "description": ["TRANSFER A", "TRANSFER B"],
    "category": "Transfers", "type": "out", "amount": [50.0, 50.0], "balance": [100.0, 50.0]})


def test_override_moves_one_transaction_and_can_be_undone(tmp_path):
    path = tmp_path / "o.csv"
    key = transaction_keys(DF)[0]
    save_overrides(path, {key: "Insurance"})
    df = apply_overrides(DF, load_overrides(path))
    assert list(df["category"]) == ["Insurance", "Transfers"]
    # The chosen name is used as is, not split by company.
    assert monthly_grid(df, 2026)[0].set_index("").loc["Insurance", "Jan"] == 50.0
    save_overrides(path, {key: ""})
    assert load_overrides(path) == {}


def test_added_rows_round_trip_and_count_in_totals(tmp_path):
    path = tmp_path / "r.csv"
    grid = added_rows_grid(load_added_rows(path), 2026)
    grid.loc[0, ["Row", "Type", "Jan", "Feb"]] = ["Rent", "Outcome", 700.0, 710.0]
    grid.loc[1, ["Row", "Type", "Jan"]] = [None, "Income", 5.0]
    assert save_added_rows(path, grid, 2026) == 1
    added = load_added_rows(path)
    again = added_rows_grid(added, 2026)
    assert list(again["Row"]) == ["Rent"] and again.loc[0, "Feb"] == 710.0
    df = with_added_rows(apply_overrides(DF, {}), added)
    g = monthly_grid(df, 2026)[0].set_index("")
    assert g.loc["Rent", "Total"] == 1410.0 and g.loc["Total outcome", "Jan"] == 800.0
    save_added_rows(path, added_rows_grid(added, 2025), 2025)
    assert len(load_added_rows(path)) == 2
    save_added_rows(path, again.iloc[0:0], 2026)
    assert load_added_rows(path).empty


def test_added_rows_accept_typed_pounds(tmp_path):
    path = tmp_path / "r.csv"
    grid = added_rows_grid(load_added_rows(path), 2026).astype(object)
    grid.loc[0] = ["Rent", "Outcome", "£1,200.50", "", None] + [""] * 9
    assert save_added_rows(path, grid, 2026) == 0
    assert list(load_added_rows(path)["amount"]) == [1200.5]


def test_new_dropdown_names_are_kept_without_duplicates(tmp_path):
    from expense_tracker.adjustments import load_row_names, save_row_name
    path = tmp_path / "names.txt"
    assert save_row_name(path, "  Gifts ", ["Nails"]) == "Gifts"
    assert save_row_name(path, "gifts") == "Gifts" and save_row_name(path, "nails", ["Nails"]) == "Nails"
    assert save_row_name(path, "  ") == ""
    assert load_row_names(path) == ["Gifts"]


def test_grid_rows_are_alphabetical():
    df = pd.DataFrame({"date": pd.Timestamp("2026-01-01"), "description": "x", "type": "out",
                       "category": ["Travel", "beauty", "Car"], "amount": [9.0, 1.0, 5.0]})
    assert list(monthly_grid(df, 2026)[0][""])[3:6] == ["beauty", "Car", "Travel"]


def test_spelling_differences_share_one_row():
    key = transaction_keys(DF)[0]
    assert apply_overrides(DF, {key: "eating out"})["category"][0] == "Eating Out"
    assert apply_overrides(DF, {key: "Travel"})["category"][0] == "Holiday"
    assert apply_overrides(DF, {key: "Nails"})["category"][0] == "Nails"


def test_money_paid_back_reduces_spending():
    from expense_tracker.adjustments import count_paid_back
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-11-01", "2026-12-01", "2026-12-02", "2026-12-03"]),
        "description": ["MEAL", "FROM A", "FROM B", "PAY"], "type": ["out", "in", "in", "in"],
        "amount": [57.0, 14.25, 14.25, 100.0], "balance": [1.0, 2.0, 3.0, 4.0],
        "category": ["Eating Out", "Transfers", "Transfers", "Salary"]})
    key = transaction_keys(df)[1]
    out = count_paid_back(apply_overrides(df, {key: "Eating Out"}))
    g = monthly_grid(out, 2026)[0].set_index("")
    assert g.loc["Eating Out", "Total"] == 42.75 and g.loc["Eating Out", "Dec"] == -14.25
    assert g.loc["Total income", "Total"] == 114.25 and g.loc["Left over", "Total"] == 71.5
