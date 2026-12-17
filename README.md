# Expense Tracker

A dashboard that shows where your money goes, built from your **Santander UK** and **Barclaycard** PDF statements. It runs on your own computer. Statements from other banks aren't supported.

It has three tabs:

- **Dashboard**: totals for a month or year, where the money went and what changed.
- **Sheet**: a year at a glance, with months across the top and categories down the side.
- **Net worth**: your bank balance plus any other accounts you type in.

## Getting started

You need Python 3.9 or newer. The commands below are for Mac and Linux; on Windows, activate with `.venv\Scripts\activate` instead.

### 1. Download and install

```bash
git clone https://github.com/poojashah6/expense-tracker.git
cd expense-tracker
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdir -p statements data
```

### 2. Add your statements

Download your statements as PDFs from online banking and save them in the `statements/` folder. File names don't matter. These work:

- Santander monthly statements
- The Santander "Transactions" export from online banking, where one file can cover several years
- Barclaycard monthly statements

To keep your PDFs somewhere else, create `data/statement_folders.txt` and list the folders in it, one per line. Their subfolders are read too.

### 3. Start the dashboard

```bash
streamlit run app.py
```

It opens at http://localhost:8501. Keep the terminal window open while you use it, and press Ctrl+C to stop. The first start is slower because it reads every PDF.

On a Mac you can run `./start.sh` instead, which starts the dashboard in the background and opens it in your browser.

### 4. Add a Desktop icon (optional, Mac only)

Run this from inside the project folder to put an **Expense Tracker** icon on your Desktop:

```bash
osacompile -o ~/Desktop/"Expense Tracker.app" -e "do shell script quoted form of \"$PWD/start.sh\""
```

Double-click it to start the dashboard and open it in your browser. If you move the project folder, delete the icon and run the command again from the new place.

### 5. Add your own rules (optional)

Common UK companies are sorted into categories for you. To add your own name and local shops, copy the example file and edit the copy:

```bash
cp personal_rules.example.json data/personal_rules.json
```

| Setting | What it's for |
| --- | --- |
| `rules` | Words to look for in any payment, and the category to use. Put your own name under "Own transfers", so moving money between your accounts isn't counted as spending. |
| `card_rules` | The same, but only for Barclaycard purchases. |
| `company_names` | A tidier name for a company whose statement text is messy. |
| `statement_account` | What to call your Santander account in the Net worth tab. |

Write the words to look for in CAPITALS. Restart the dashboard after changing this file.

## Using it

### Each month

1. Save the new PDF with your other statements.
2. Refresh the page. The new statement is added automatically.
3. Open the **Sheet** tab and look at "Payments to check". These are payments the app wasn't sure about. Tick OK, or pick a better row.
4. Open the **Net worth** tab and type in the latest balances for your other accounts. Your Santander balance updates by itself.

In the Sheet tab you can also add rows by hand, for things like cash, and download the figures as CSV.

### What counts as spending

- **Barclaycard:** each purchase counts. Payments to the card don't, so nothing is counted twice.
- **Other credit cards** (such as American Express): their statements can't be read, so the payments from Santander count instead.
- **Savings and transfers between your own accounts:** not counted.
- **Money paid back to you:** under "Payments to check", pick the row it was for (such as Eating Out). It comes off that row in the month it arrives. Until then it counts as income.

### If something looks wrong

- **The page doesn't open:** the dashboard isn't running. Start it again (step 3).
- **A statement is missing from the figures:** look for a warning at the top of the page. It names any file that couldn't be read.
- **The same statement was saved twice, or dates overlap:** that's fine, each payment is counted once.
- **Months are missing:** the Sheet tab lists missing Barclaycard months and the date your Santander statements go up to.
- **A folder can't be found:** if you moved or renamed it, update `data/statement_folders.txt`.

## Keeping your data private

Git ignores `statements/`, `data/`, and all PDF and CSV files, so they aren't uploaded when you push. They are still in the project folder, so don't zip or send the folder itself to anyone. Keep names and other personal details in `data/personal_rules.json`, not in the code.

## How it works

- `expense_tracker/parser.py` reads two Santander layouts: the monthly "Your transactions" statement and the online-banking "Transactions" history export (one file covering several years). Money in/out is derived from balance changes, so it doesn't depend on column positions.
- `expense_tracker/barclaycard.py` reads Barclaycard statements. Purchases count as outcome on the day they were made, refunds reduce it, and payments to the card are ignored. A statement whose rows don't add up to its printed totals is rejected with a warning.
- `expense_tracker/categories.py` holds keyword rules for common UK companies. Your own rules in `data/personal_rules.json` are tried first (see [Add your own rules](#5-add-your-own-rules-optional)). Transfers between your own accounts are put under "Own transfers" and left out of the totals. Names you give a company under "Payments to check" are saved to `data/category_rules.csv`.
- The **Dashboard** tab is a quick overview of one month or year: totals, where the money went, what changed, the last 12 months and year by year.
- The **Sheet** tab shows one year as a grid: months across the top, income and outcome categories down the side. Subscriptions, insurance, phone and car finance get one row per company (`SPLIT_BY_COMPANY` in `expense_tracker/summary.py`). Under the grid you can pick a row for payments the app is unsure about (`data/sheet_changes.csv`), add names to that dropdown (`data/sheet_row_names.txt`) and add your own rows (`data/sheet_added_rows.csv`). Every transaction is listed at the bottom, with filters. Both can be downloaded as CSV.
- `expense_tracker/networth.py` backs the **Net worth** tab. Balances for other accounts (savings, investments, pensions, ...) are typed into one table in the tab, saved together, and kept in `data/net_worth.csv` (git-ignored). The Santander current account balance comes from the statements automatically, so it isn't in the form.
- `expense_tracker/cache.py` keeps each statement it has read in `data/cache/` (git-ignored), so only new PDFs take time to load. The folder is safe to delete.
- Statements are git-ignored since they contain personal data.

## Tests

```bash
pytest
```
