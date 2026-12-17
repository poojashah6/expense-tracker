"""Keyword-based categorisation.

The rules here are common UK companies. Your own (names, local shops) go in data/personal_rules.json,
which is git-ignored, and are tried first. See personal_rules.example.json.
"""
from pathlib import Path

import pandas as pd

from expense_tracker.personal import PERSONAL

# First matching rule wins; keywords are matched case-insensitively against the description.
RULES = PERSONAL["rules"] + [
    ("Fees", ["MAINTAINING THE ACCOUNT", "MONTHLY FEE"]),
    ("Own transfers", ["LIMITED ACCESS SAVER", "FIXED RATE ISA"]),
    ("Interest & Cashback", ["INTEREST PAID", "CASHBACK"]),
    ("Deposits", ["DEPOSIT PROTECTION"]),
    ("Salary", ["BANK GIRO CREDIT", "SALARY", "PAYROLL"]),
    ("Savings & Investments", ["VANGUARD", "SAVING", "TRADING 212", "NUTMEG"]),
    ("AI", ["OPENAI", "CHATGPT", "ANTHROPIC", "CLAUDE.AI", "GOOGLE WORKSPACE"]),
    ("Subscriptions", ["SPOTIFY", "NETFLIX", "DISNEY", "AMAZON PRIME", "APPLE.COM", "ICLOUD",
                       "SKY CINE", "HBO"]),
    ("Phone & Utilities", [" O2 ", "VODAFONE", " EE ", " THREE ", " BT ", "OCTOPUS", "BRITISH GAS", "THAMES WATER",
                           "LEBARA"]),
    # Barclaycard purchases are read from its own statements, so payments to it are not spending.
    ("Credit Card", ["B/CARD", "BARCLAYCARD"]),
    # No statements for these, so the payments themselves count as spending.
    ("Other credit cards", ["AMERICAN EXP", "AMEX", "SANTANDERCARDS", "NW TRAVEL REWARD", "MBNA"]),
    ("Insurance", ["VITALITY", "AVIVA INS", "INSURANCE"]),
    ("Groceries", ["TESCO", "SAINSBURY", "ASDA", "LIDL", "ALDI", "WAITROSE", "MORRISONS"]),
    ("Transport", ["TFL", "UBER", "TRAINLINE", "NATIONAL RAIL"]),
    ("Eating Out", ["DELIVEROO", "JUST EAT", "MCDONALD", "STARBUCKS", "PRET", "DOMINO", "NANDO",
                    "GREGGS", "COSTA COFFEE", "RESTAURANT"]),
    ("Transfers", ["BILL PAYMENT", "FASTER PAYMENTS", "TRANSFER"]),
    ("Shopping", ["AMAZON", "AMZN", "WH SMITH", "ARGOS", "IKEA", "JOHN LEWIS", "PRIMARK", "ZARA"]),
    ("Health", ["PHARMACY", "BOOTS", "SUPERDRUG"]),
    ("Holiday", ["EASYJET", "RYANAIR", "BRITISH AIRWAYS", "BOOKING.COM", "AIRBNB"]),
    ("Charity", ["JG *", "JUSTGIVING"]),
]

# Extra rules for card purchases only, tried before RULES. Shop names are too short and varied to
# risk matching them against bank transfers and their references.
CARD_RULES = PERSONAL["card_rules"] + [
    ("Car Insurance", ["GOSKIPPY", "HASTINGS INSURANCE"]),
    ("Fees", ["TRANSACTION FEE"]),
    ("Groceries", ["CO-OP GROUP", "ICELAND", "MINI MART", "TGTG"]),
    ("Parking & Car", ["PARKING", "RINGGO", "PAYBYPHONE", "APCOA", "PETROL", "POD POINT"]),
    ("HMRC", ["HMCTS", "HMCOURTS", "PASSPORT OFFICE", "CITY COUNCIL"]),
    ("Holiday", ["TRIP.COM", "LOVEHOLIDAYS", "EXPEDIA", "AGODA", "HOLIDAYEXTRAS", "HOLIDAY INNS",
                 "GETYOURGUIDE", "VIATOR"]),
    ("Transport", ["NATIONAL EXPRESS"]),
    ("Health", ["DENTAL", "SPECSAVERS"]),
    ("Fitness", ["BETTER.ORG"]),
    ("Beauty", ["SPACE NK", "SEPHORA", "BEAUTY BAY", "BODY SHOP"]),
    ("Charity", ["JG *", "CANCER RESEARCH", "FUNDRAISING"]),
    ("Going Out", ["ODEON", "AXS TICKETS", "TODAYTIX"]),
    ("Games & Apps", ["NINTENDO", "STEAM PURCHASE", "STEAMGAMES"]),
    ("AI", ["CLAUDE"]),
    ("Subscriptions", ["PRIMEVIDEO", "PRIME VIDEO"]),
    ("Phone & Utilities", ["LYCAMOBILE"]),
    ("Shopping", ["APPLE STORE", "SHEIN", "MARKS&SPENCER", "H M HENNES", "TIKTOK SHOP", "EBAY", "ETSY", "B&Q",
                  "B&M", "DUNELM", "TKMAXX", "TK MAXX", "UNIQLO", "BOOHOO", "DEBENHAMS", "NEW LOOK"]),
    ("Post & Delivery", ["POST OFFICE", "ROYAL MAIL"]),
    ("Eating Out", ["UBER *EATS", "KFC", "PAPA JOHN", "CHIPOTLE", "ITSU", "WASABI", "WINGSTOP", "SUBWAY", "PIZZA",
                    "SUSHI", "BURGER", "KEBAB", "COFFEE", "CAFE", "CAFFE", "COSTA", "ICE CREAM", "BREAKFAST",
                    "BISTRO", "ESPRESSO HOUSE"]),
]
CARD_ACCOUNT = "Barclaycard"

# Categories that move money around rather than being real income/spending.
NON_SPENDING = {"Savings & Investments", "Credit Card", "Own transfers"}


def tidy_name(name: str) -> str:
    """Use the built-in spelling, so "Eating out" and "Eating Out" are one row."""
    known = {c.lower(): c for c in ["Other", *NON_SPENDING, *(c for c, _ in RULES + CARD_RULES)]}
    known["travel"] = "Holiday"  # one row for trips, whichever word is used
    return known.get(name.strip().lower(), name.strip())


def load_user_rules(path: Path) -> list:
    """User rules as (keyword, category) pairs; they take priority over RULES."""
    if not path.exists():
        return []
    df = pd.read_csv(path).dropna()
    return list(zip(df["keyword"].astype(str), df["category"].astype(str).map(tidy_name)))


def save_user_rule(path: Path, keyword: str, category: str) -> None:
    rules = [r for r in load_user_rules(path) if r[0] != keyword] + [(keyword, category)]
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rules, columns=["keyword", "category"]).to_csv(path, index=False)


def card_merchant(description: str) -> str:
    """The company part of a card purchase, 'Sunday Archives Ltd, London' -> 'Sunday Archives Ltd'."""
    return description.split(",")[0].split(" (")[0].strip()


def categorise(description: str, user_rules=(), card=False) -> str:
    d = description.upper()
    for keyword, category in user_rules:
        if keyword.upper() in d:
            return category
    for category, keywords in (CARD_RULES + RULES if card else RULES):
        if any(k in d for k in keywords):
            return category
    return "Other"


def add_categories(df: pd.DataFrame, user_rules=()) -> pd.DataFrame:
    df = df.copy()
    card = df["account"] == CARD_ACCOUNT if "account" in df else [False] * len(df)
    df["category"] = [categorise(d, user_rules, c) for d, c in zip(df["description"], card)]
    return df
