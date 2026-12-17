import pandas as pd
import pytest

from expense_tracker.adjustments import transaction_keys
from expense_tracker.barclaycard import is_barclaycard, parse_barclaycard
from expense_tracker.parser import combine_accounts

FIRST = ("Your Mastercard statement\nNumber 1111 2222 3333 4444\nbarclaycard.co.uk/login\n09 January 2026\n"
         "Your previous balance: £100.00")
LEFT = """Your transactions
Cardholders and their references
Miss A Test reference: 005
Mrs B Test reference: 013
Your previous balance £100.00
Payments towards your account £100.00
06 Jan Payment By Direct Debit £100.00
Transactions, interest and charges £37.00
How you've used your card £35.00
20 Dec 005 Tfl Travel CH, Tfl.Gov.UK/CP e £10.00
20 Dec 005 Tfl Travel CH, Tfl.Gov.UK/CP e £10.00
21 Dec 013 Sumup *Some Place, e £20.00
Northaw
Ways to pay
Direct Debit"""
RIGHT = """Page 2 of 4 // MISS A TEST // January 2026
02 Jan 005 Shop Ltd, London -£5.00
Promotional transactions £0.00
You had no promotional transactions
Interest and charges £2.00
05 Jan Interest £2.00
Your new balance £37.00
Minimum payment £5.00"""


def test_purchases_refunds_years_and_wrapped_lines():
    assert is_barclaycard(FIRST)
    df = parse_barclaycard(FIRST, [LEFT, RIGHT])
    assert list(df["amount"]) == [10.0, 10.0, 20.0, -5.0, 2.0]
    assert df["date"][0] == pd.Timestamp("2025-12-20") and df["date"][3] == pd.Timestamp("2026-01-02")
    assert df["description"][2] == "Sumup *Some Place, Northaw (Mrs B Test)"
    assert not df["description"].str.contains("Payment").any()
    assert set(df["type"]) == {"out"}


def test_refund_among_payments_reduces_spending():
    left = LEFT.replace("account £100.00\n", "account £107.00\n04 Jan Refund Shop £7.00\n")
    df = parse_barclaycard(FIRST, [left, RIGHT.replace("balance £37.00", "balance £30.00")])
    assert df["amount"].sum() == 30.0


def test_wrong_total_is_rejected():
    with pytest.raises(ValueError, match="add up"):
        parse_barclaycard(FIRST, [LEFT.replace("card £35.00", "card £36.00"), RIGHT])


def test_same_statement_twice_counts_once_and_equal_fares_are_kept():
    df = parse_barclaycard(FIRST, [LEFT, RIGHT])
    merged = combine_accounts([df, df.copy()])
    assert len(merged) == 5
    assert transaction_keys(merged).is_unique


def test_missing_statements():
    from expense_tracker.summary import missing_statements
    issued = pd.to_datetime(["2026-07-09", "2026-09-09"])
    assert [str(m) for m in missing_statements(issued, pd.Timestamp("2026-10-20"))] == ["2026-08", "2026-10"]
    assert [str(m) for m in missing_statements(issued, pd.Timestamp("2026-10-02"))] == ["2026-08"]


def test_card_rules_only_apply_to_card_purchases():
    from expense_tracker.categories import add_categories, card_merchant
    df = pd.DataFrame({"description": ["Uber *Eats, London", "Espresso House 7137, Oslo", "BILL PAYMENT TO PIZZA"],
                       "account": ["Barclaycard", "Barclaycard", "Santander"]})
    assert list(add_categories(df)["category"]) == ["Eating Out", "Eating Out", "Transfers"]
    assert card_merchant("Sunday Archives Ltd, London (Mrs B Test)") == "Sunday Archives Ltd"


def test_ai_tools_share_one_row():
    from expense_tracker.categories import add_categories
    df = pd.DataFrame({"description": ["Openai *Chatgpt Subscr, San Francisco", "Google Workspace_Test, London",
                                       "Claude.AI Subscription, San Francisco", "Anthropic, San Francisco"],
                       "account": "Barclaycard"})
    assert set(add_categories(df)["category"]) == {"AI"}


def test_car_insurers_share_one_row():
    from expense_tracker.categories import add_categories
    df = pd.DataFrame({"description": ["www.Goskippy.com, Bristol", "Hastings Insurance, 0333 000 0000"],
                       "account": "Barclaycard"})
    assert set(add_categories(df)["category"]) == {"Car Insurance"}
