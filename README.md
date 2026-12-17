# Expense Tracker

Parses Santander UK and Barclaycard PDF statements and shows an income/outcome dashboard (Streamlit).

## Run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Put PDFs in `statements/`. All PDFs in the folder are always loaded and merged. To read other folders as well (subfolders included), list them in `data/statement_folders.txt`, one per line; new PDFs there are picked up on refresh. Overlapping statements are de-duplicated by date, amount and running balance.

## Adding a new statement

1. Download the PDF from Santander or Barclaycard.
2. Save it in `statements/`, or in a folder listed in `data/statement_folders.txt` (subfolders are fine there). The file name doesn't matter.
3. Refresh the dashboard at http://localhost:8501. The new statement is added automatically.
4. Open the **Sheet** tab and name anything under "Payments to check".

Overlapping dates, or the same statement saved twice, are only counted once. If a statement can't be read, the dashboard shows a warning with the file name and leaves it out of the figures. The Sheet also lists any missing Barclaycard months and the date the Santander statements go up to.

If the page doesn't open, the dashboard isn't running (for example after a restart). Run `./start.sh`, or start it from Terminal and keep that window open:

```bash
cd path/to/expense_tracker
.venv/bin/streamlit run app.py
```

If you move or rename a folder listed in `data/statement_folders.txt`, update it there.

### What counts as spending

- **Money paid back to you:** under "Payments to check", pick the row it was for (such as Eating Out). It comes off that row in the month it arrives. Until then it counts as income.
- **Barclaycard:** each purchase counts. Payments to the card don't, so nothing is counted twice.
- **Other credit cards** (such as American Express): there are no statements for these, so the payments from Santander count instead.

## How it works

- `expense_tracker/parser.py` reads two Santander layouts: the monthly "Your transactions" statement and the online-banking "Transactions" history export (one file covering several years). Money in/out is derived from balance changes, so it doesn't depend on column positions.
- `expense_tracker/barclaycard.py` reads Barclaycard statements. Purchases count as outcome on the day they were made, refunds reduce it, and payments to the card are ignored. A statement whose rows don't add up to its printed totals is rejected with a warning.
- `expense_tracker/categories.py` holds keyword rules for common UK companies. Your own rules go in `data/personal_rules.json` (git-ignored) and are tried first; copy `personal_rules.example.json` there to start, and write keywords in capitals. List your own name under "Own transfers" so moving money between your accounts isn't counted as spending. Those transfers, and ones to savings accounts, are categorized as "Own transfers" and left out of the totals. Names you give a company under "Payments to check" are saved to `data/category_rules.csv`.
- The **Dashboard** tab is a quick overview of one month or year: totals, where the money went, what changed, the last 12 months and year by year.
- The **Sheet** tab shows one year as a grid: months across the top, income and outcome categories down the side. Subscriptions, insurance, phone and car finance get one row per company (`SPLIT_BY_COMPANY` in `expense_tracker/summary.py`). Under the grid you can pick a row for payments the app is unsure about (`data/sheet_changes.csv`), add names to that dropdown (`data/sheet_row_names.txt`) and add your own rows (`data/sheet_added_rows.csv`). Every transaction is listed at the bottom, with filters. Both can be downloaded as CSV.
- `expense_tracker/networth.py` backs the **Net worth** tab. Balances for other accounts (savings, investments, pensions, ...) are typed into one table in the tab, saved together, and kept in `data/net_worth.csv` (git-ignored). The Santander current account balance comes from the statements automatically, so it isn't in the form.
- `expense_tracker/cache.py` keeps each statement it has read in `data/cache/` (git-ignored), so only new PDFs take time to load. The folder is safe to delete.
- Statements are git-ignored since they contain personal data.

## Test

```bash
pytest
```
