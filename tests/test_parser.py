import pandas as pd

from expense_tracker.categories import categorise
from expense_tracker.parser import parse_text

SAMPLE = """Some header
Your transactions 15th Dec 2026 to 14th Jan 2027
Date Description Money in Money out £ Balance
15th Dec Balance brought forward from previous statement 1,000.00
15th Dec MAINTAINING THE ACCOUNT - MONTHLY FEE 5.00 995.00
16th Dec CARD PAYMENT TO Spotify ON 16-12-2026 12.99 982.01
FASTER PAYMENTS RECEIPT REF.XYZ FROM VANGUARD ASSET
20th Dec 28.45 1,010.46
MANAGEMENT LIMITED C
28th Dec BANK GIRO CREDIT REF ACME LTD 3,000.00 4,010.46
2nd Jan DIRECT DEBIT PAYMENT TO O2 REF D1 19.00 3,991.46
14th Jan Balance carried forward to next statement: 3,991.46
Page 2 footer
"""


def test_parse_rows_and_direction():
    df = parse_text(SAMPLE)
    assert len(df) == 5
    assert list(df["type"]) == ["out", "out", "in", "in", "out"]
    assert df["amount"].round(2).tolist() == [5.0, 12.99, 28.45, 3000.0, 19.00]


def test_year_rollover_and_totals():
    df = parse_text(SAMPLE)
    assert df["date"].iloc[0] == pd.Timestamp("2026-12-15")
    assert df["date"].iloc[-1] == pd.Timestamp("2027-01-02")
    inn = df.loc[df.type == "in", "amount"].sum()
    out = df.loc[df.type == "out", "amount"].sum()
    assert round(1000 + inn - out, 2) == 3991.46


def test_multiline_description_without_own_text():
    df = parse_text(SAMPLE)
    assert df["description"].iloc[2] == (
        "FASTER PAYMENTS RECEIPT REF.XYZ FROM VANGUARD ASSET MANAGEMENT LIMITED C")


def test_categorise():
    assert categorise("CARD PAYMENT TO Spotify") == "Subscriptions"
    assert categorise("something unknown") == "Other"


HISTORY_TEXT = """Santander
Online Banking
Transactions
Transaction date: 01/01/2020 to 25/10/2026
Account number: xxxx xxxx xxxx 1234
Date Description Money In Money Out Balance
14/10/2026 INTEREST PAID AFTER TAX 0.00 £ 12.34 £ 1,049.34
DEDUCTED
12/10/2026 BILL PAYMENT VIA FASTER £ 20.00 £ 1,037.00
PAYMENT TO ALEX EXAMPLE
Page 1 of 2
Santander
Online Banking
Transactions
Transaction date: 01/01/2020 to 25/10/2026
Account number: xxxx xxxx xxxx 1234
Date Description Money In Money Out Balance
09/10/2026 DIRECT DEBIT PAYMENT TO O2 £ 19.00 £ 1,057.00
"""


def test_history_export_layout():
    df = parse_text(HISTORY_TEXT)
    assert list(df["date"].dt.strftime("%Y-%m-%d")) == ["2026-10-09", "2026-10-12", "2026-10-14"]
    assert list(df["type"]) == ["out", "out", "in"]
    assert list(df["amount"]) == [19.00, 20.0, 12.34]
    assert df.loc[2, "description"] == "INTEREST PAID AFTER TAX DEDUCTED"
    assert df.loc[1, "description"] == "BILL PAYMENT VIA FASTER PAYMENT TO ALEX EXAMPLE"
    assert df.loc[2, "balance"] == 1049.34


def test_merge_statements_drops_cross_file_overlap_but_keeps_repeats_within_one():
    from expense_tracker.parser import merge_statements
    day = pd.Timestamp("2026-06-07")
    row = {"date": day, "amount": 250.0, "balance": 100.0, "type": "out"}
    long = pd.DataFrame([{**row, "description": "A"}, {**row, "description": "B"},
                         {**row, "date": pd.Timestamp("2026-06-08"), "description": "C"}])
    short = pd.DataFrame([{**row, "description": "A (different wording)"}])
    merged = merge_statements([short, long])
    assert sorted(merged["description"]) == ["A", "B", "C"]
