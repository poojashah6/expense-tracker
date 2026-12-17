"""Your own settings, kept in data/personal_rules.json so they stay out of git."""
import json
from pathlib import Path

PERSONAL_FILE = Path(__file__).parent.parent / "data" / "personal_rules.json"


def load_personal(path: Path) -> dict:
    """The settings in `path`, with defaults for anything missing (or if there is no file)."""
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return {"statement_account": data.get("statement_account", "Santander"),
            "company_names": data.get("company_names", {}),
            "rules": [(category, words) for category, words in data.get("rules", [])],
            "card_rules": [(category, words) for category, words in data.get("card_rules", [])]}


PERSONAL = load_personal(PERSONAL_FILE)
