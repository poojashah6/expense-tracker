import pandas as pd

from expense_tracker.networth import (balance_history, latest_balances, load_snapshots,
                                      save_snapshots, statement_snapshots)


def _snaps():
    return pd.DataFrame({
        "date": pd.to_datetime(["2026-01-01", "2026-02-01", "2026-01-15"]),
        "account": ["Vanguard", "Vanguard", "HSBC ISA"],
        "type": ["Investments", "Investments", "Cash ISA"],
        "balance": [1000.0, 1200.0, 500.0],
    })


def test_latest_balances_uses_most_recent_entry():
    latest = latest_balances(_snaps()).set_index("account")["balance"]
    assert latest["Vanguard"] == 1200.0
    assert latest["HSBC ISA"] == 500.0


def test_history_carries_balances_forward():
    hist = balance_history(_snaps())
    assert hist.loc["2026-01-20", "Vanguard"] == 1000.0
    assert hist.loc["2026-01-20", "HSBC ISA"] == 500.0
    assert hist.loc["2026-01-10", "HSBC ISA"] == 0.0


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "data" / "nw.csv"
    save_snapshots(_snaps(), path)
    loaded = load_snapshots(path)
    assert len(loaded) == 3
    assert loaded["balance"].sum() == 2700.0


def test_statement_snapshots_takes_last_balance_per_day():
    tx = pd.DataFrame({"date": pd.to_datetime(["2026-01-01", "2026-01-01", "2026-01-02"]),
                       "balance": [10.0, 20.0, 30.0]})
    snaps = statement_snapshots(tx)
    assert list(snaps["balance"]) == [20.0, 30.0]


def test_statement_and_manual_entry_for_same_account_count_once():
    stmt = pd.DataFrame({"date": pd.to_datetime(["2026-10-14"]), "account": ["Santander"],
                         "type": "Current account", "balance": [5100.0]})
    manual = pd.DataFrame({"date": pd.to_datetime(["2026-10-20"]), "account": ["Santander"],
                           "type": "Current account", "balance": [5000.0]})
    latest = latest_balances(pd.concat([stmt, manual], ignore_index=True))
    assert len(latest) == 1 and latest["balance"].iloc[0] == 5000.0
    same_day = manual.assign(date=pd.to_datetime("2026-10-14"))
    latest = latest_balances(pd.concat([stmt, same_day], ignore_index=True))
    assert latest["balance"].iloc[0] == 5000.0


def test_resample_monthly_keeps_last_balance_per_month():
    from expense_tracker.networth import resample_history
    hist = balance_history(_snaps())
    monthly = resample_history(hist, "Monthly")
    assert monthly.loc["Jan 2026", "Vanguard"] == 1000.0
    assert monthly.loc["Feb 2026", "Vanguard"] == 1200.0
    assert len(resample_history(hist, "Daily")) == len(hist)


def test_monthly_change_is_like_for_like():
    from expense_tracker.networth import monthly_change, total_change
    snaps = pd.DataFrame({
        "date": pd.to_datetime(["2026-09-01", "2026-10-01", "2026-10-20"]),
        "account": ["A", "A", "New"], "type": "Cash", "balance": [1000.0, 1100.0, 5000.0]})
    ch = monthly_change(snaps, today="2026-10-24").set_index("account")
    assert ch.loc["A", "previous"] == 1000.0 and ch.loc["A", "change"] == 100.0
    assert pd.isna(ch.loc["New", "previous"])
    change, pct, newer = total_change(ch.reset_index())
    assert change == 100.0 and round(pct, 1) == 10.0 and newer == 1


def test_growth_summary_and_interest():
    from expense_tracker.networth import estimated_interest, growth_summary
    g = growth_summary(_snaps()).set_index("account")
    assert g.loc["Vanguard", "change"] == 200.0 and round(g.loc["Vanguard", "change_pct"], 1) == 20.0
    assert pd.isna(g.loc["HSBC ISA", "change"])
    rates = pd.DataFrame({"account": ["HSBC ISA"], "rate": [4.0]})
    est = estimated_interest(latest_balances(_snaps()), rates).set_index("account")
    assert est.loc["HSBC ISA", "per_year"] == 20.0 and pd.isna(est.loc["Vanguard", "per_year"])


def test_typed_balances_and_same_day_corrections():
    from expense_tracker.networth import add_balances, parse_balance
    assert [parse_balance(t) for t in ["£1,200.50", "0", "-35", "", None, "£"]] == [1200.5, 0.0, -35.0, None, None, None]
    fix = pd.DataFrame({"date": [pd.Timestamp("2026-02-01")], "account": ["Vanguard"],
                        "type": ["Investments"], "balance": [1250.0]})
    out = add_balances(_snaps(), fix)
    assert len(out) == 3 and latest_balances(out).set_index("account")["balance"]["Vanguard"] == 1250.0
