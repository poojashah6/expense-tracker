import pandas as pd

from expense_tracker.summary import income_outcome

DF = pd.DataFrame({
    "date": pd.to_datetime(["2025-12-05", "2026-01-10", "2026-01-20", "2026-02-01"]),
    "type": ["in", "in", "out", "out"],
    "amount": [100.0, 200.0, 50.0, 30.0],
})


def test_by_month_includes_net_and_missing_sides():
    s = income_outcome(DF, "Month").set_index("period")
    assert list(s.index) == ["2025-12", "2026-01", "2026-02"]
    assert s.loc["2026-01", "Net"] == 150.0
    assert s.loc["2026-02", "Income"] == 0.0


def test_by_year_and_total():
    y = income_outcome(DF, "Year").set_index("period")
    assert y.loc["2025", "Income"] == 100.0 and y.loc["2026", "Outcome"] == 80.0
    t = income_outcome(DF, "Total")
    assert len(t) == 1 and t["Income"][0] == 300.0 and t["Net"][0] == 220.0


def test_empty():
    assert income_outcome(DF.iloc[0:0], "Month").empty


def test_tax_year_boundaries():
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-04-05", "2026-04-06", "2027-04-05", "2026-01-01"]),
        "type": "in", "amount": [1.0, 2.0, 4.0, 8.0]})
    s = income_outcome(df, "Tax year").set_index("period")
    assert s.loc["2025/26", "Income"] == 9.0
    assert s.loc["2026/27", "Income"] == 6.0


def test_sheet_rows_splits_in_and_out_newest_first():
    from expense_tracker.summary import sheet_rows
    sheet = sheet_rows(DF.assign(description="X", category="Other", balance=1.0))
    assert len(sheet) == len(DF)
    assert list(sheet["Date"]) == list(DF["date"][::-1])
    assert sheet["Money in"].sum() == 300.0 and sheet["Money out"].sum() == 80.0
    assert sheet.loc[0, "Money out"] == 30.0 and pd.isna(sheet.loc[0, "Money in"])


def test_monthly_grid():
    from expense_tracker.summary import monthly_grid
    df = DF.assign(category=["Salary", "Salary", "Food", "Own transfers"], description="X")
    grid, kinds = monthly_grid(df, 2026, {"Own transfers"})
    assert len(grid) == len(kinds)
    g = grid.set_index("")
    assert g.loc["Salary", "Jan"] == 200.0 and g.loc["Salary", "Total"] == 200.0
    assert g.loc["Left over", "Jan"] == 150.0 and g.loc["Total outcome", "Total"] == 50.0
    assert g.loc["Own transfers (out)", "Feb"] == 30.0
    assert g.loc["Total outcome", "Feb"] == 0.0 and pd.isna(g.loc["Total outcome", "Mar"])
    only_in, _ = monthly_grid(df, 2025)
    assert only_in.set_index("").loc["Left over", "Dec"] == 100.0


def test_company_name():
    from expense_tracker.summary import company_name
    assert company_name("CARD PAYMENT TO Spotify P12A345B67 ON 18-06-2025") == "Spotify"
    assert company_name("CARD PAYMENT TO NETFLIX.COM ON 08-01-2026") == "Netflix"
    assert company_name("DIRECT DEBIT PAYMENT TO O2 REF D123, MANDATE NO 0012") == "O2"
    assert company_name("DIRECT DEBIT PAYMENT TO THAMES WATER REF 1, MANDATE NO 2") == "Thames Water"


def test_monthly_grid_splits_subscriptions_by_company():
    from expense_tracker.summary import monthly_grid
    df = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-02-02", "2026-02-03"]),
        "description": ["CARD PAYMENT TO SPOTIFY ON 01-01-2026", "CARD PAYMENT TO NETFLIX.COM ON 02-01-2026",
                        "CARD PAYMENT TO Netflix ON 02-02-2026", "CREDIT FROM Disney Plus ON 03-02-2026"],
        "category": "Subscriptions", "type": ["out", "out", "out", "in"], "amount": [12.0, 5.0, 6.0, 3.0]})
    g = monthly_grid(df, 2026)[0].set_index("")
    assert "Subscriptions" not in g.index
    assert g.loc["Spotify", "Total"] == 12.0 and g.loc["Netflix", "Total"] == 11.0
    assert g.loc["Disney Plus refund", "Feb"] == 3.0 and g.loc["Total outcome", "Total"] == 23.0


def test_part_year_is_compared_with_the_same_part_of_last_year():
    from expense_tracker.summary import category_changes, compare_periods, top_categories
    df = pd.DataFrame({
        "date": pd.to_datetime(["2025-01-02", "2025-12-30", "2026-02-01", "2026-03-10"]), "type": "out",
        "category": ["Food", "Holiday", "Food", "Car"], "amount": [10.0, 500.0, 25.0, 5.0]})
    now, before = compare_periods(df, pd.Period("2026", "Y"))
    assert now["amount"].sum() == 30.0 and before["amount"].sum() == 10.0
    assert category_changes(now, before).values.tolist() == [["Food", 15.0], ["Car", 5.0]]
    assert compare_periods(df, pd.Period("2025", "Y"))[1] is None
    many = pd.DataFrame({"type": "out", "category": list("abcdefghij"), "amount": range(10, 0, -1)})
    top = top_categories(many)
    assert len(top) == 8 and top["category"].iloc[-1] == "Everything else" and top["amount"].sum() == 55
