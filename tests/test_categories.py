from expense_tracker.categories import categorise, load_user_rules, save_user_rule


def test_user_rules_override_and_persist(tmp_path):
    path = tmp_path / "rules.csv"
    assert categorise("CARD PAYMENT TO TESCO") == "Groceries"
    assert categorise("CARD PAYMENT TO GYM") == "Other"
    save_user_rule(path, "gym", "Health")
    save_user_rule(path, "TESCO", "Household")
    rules = load_user_rules(path)
    assert categorise("CARD PAYMENT TO GYM", rules) == "Health"
    assert categorise("CARD PAYMENT TO TESCO", rules) == "Household"
    save_user_rule(path, "gym", "Fitness")
    assert dict(load_user_rules(path))["gym"] == "Fitness"


def test_personal_rules_are_optional_and_read_from_file(tmp_path):
    from expense_tracker.personal import load_personal
    path = tmp_path / "personal_rules.json"
    assert load_personal(path) == {"statement_account": "Santander", "company_names": {}, "rules": [],
                                   "card_rules": []}
    path.write_text('{"rules": [["Own transfers", ["SAM EXAMPLE"]]]}')
    personal = load_personal(path)
    assert personal["rules"] == [("Own transfers", ["SAM EXAMPLE"])] and personal["card_rules"] == []


def test_example_file_is_valid():
    from pathlib import Path
    from expense_tracker.personal import load_personal
    assert load_personal(Path(__file__).parent.parent / "personal_rules.example.json")["rules"]


def test_transfers_to_other_people_still_count():
    from expense_tracker.categories import NON_SPENDING
    assert categorise("BILL PAYMENT TO ALEX EXAMPLE") == "Transfers"
    assert "Own transfers" in NON_SPENDING and "Transfers" not in NON_SPENDING


def test_transfers_to_own_savings_accounts_are_internal():
    assert categorise("TRANSFER TO LIMITED ACCESS SAVER") == "Own transfers"
    assert categorise("TRANSFER TO FIXED RATE ISA") == "Own transfers"
