from datetime import date
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.io as pio
import streamlit as st

from expense_tracker.adjustments import (UNSURE, added_rows_grid, apply_overrides, count_paid_back, load_added_rows,
                                         load_overrides, load_row_names, save_added_rows,
                                         save_overrides, save_row_name,
                                         transaction_keys, with_added_rows)
from expense_tracker.barclaycard import AnnualSummary
from expense_tracker.cache import read_pdf
from expense_tracker.categories import (CARD_ACCOUNT, CARD_RULES, NON_SPENDING, RULES, add_categories,
                                        card_merchant, load_user_rules,
                                        save_user_rule)
from expense_tracker.networth import (ACCOUNT_TYPES, RESOLUTIONS, PENSION, STATEMENT_ACCOUNT,
                                      add_balances,
                                      balance_history, estimated_interest, growth_summary,
                                      latest_balances, load_rates, load_snapshots,
                                      monthly_change, parse_balance, resample_history, save_rates,
                                      save_snapshots, statement_snapshots, total_change)
from expense_tracker.parser import BANK_ACCOUNT, combine_accounts
from expense_tracker.summary import (MONTHS, category_changes, compare_periods, income_outcome,
                                     missing_statements, monthly_grid, period_labels,
                                     sheet_rows, top_categories)
from expense_tracker.tables import EMPTY, html_table, pounds

STATEMENTS_DIR = Path(__file__).parent / "statements"
NET_WORTH_FILE = Path(__file__).parent / "data" / "net_worth.csv"
RATES_FILE = Path(__file__).parent / "data" / "account_rates.csv"
# Other folders to read statements from, one per line. They are only read, never changed.
FOLDERS_FILE = Path(__file__).parent / "data" / "statement_folders.txt"
CACHE_DIR = Path(__file__).parent / "data" / "cache"
OVERRIDES_FILE = Path(__file__).parent / "data" / "sheet_changes.csv"
ROW_NAMES_FILE = Path(__file__).parent / "data" / "sheet_row_names.txt"
ADDED_ROWS_FILE = Path(__file__).parent / "data" / "sheet_added_rows.csv"
NEW_TYPE = "➕ Add new type…"

PASTEL = ["#c76b8a", "#f2b5c8", "#b8a1d9", "#a8d5ba", "#f7d29c", "#9fc5e8",
          "#e8a0a0", "#d9c3e8", "#c5e0c0", "#f5c6aa", "#a0d8d0", "#e7d4dc"]
pio.templates["pastel"] = pio.templates["plotly_white"]
pio.templates["pastel"].layout.update(
    colorway=PASTEL, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(255,253,251,0.6)",
    font=dict(color="#4a2d32"))
pio.templates.default = "pastel"

st.set_page_config(page_title="Expense Tracker", layout="wide")
st.title("Expense Tracker")
page = st.segmented_control("Page", ["Dashboard", "Sheet", "Net worth"], default="Dashboard", key="page",
                            width="stretch", label_visibility="collapsed") or "Dashboard"
paths = sorted(STATEMENTS_DIR.glob("*.pdf"))
for line in FOLDERS_FILE.read_text().splitlines() if FOLDERS_FILE.exists() else []:
    if not line.strip():
        continue
    folder = Path(line.strip()).expanduser()
    if folder.is_dir():
        paths += sorted(p for p in folder.rglob("*") if p.suffix.lower() == ".pdf")
    else:
        st.warning(f"Can't find the statements folder **{folder}**. Has it been moved or renamed?")
# Keyed by content, so a PDF that is in two folders is read once.
files = [(name, content) for content, name in {p.read_bytes(): p.name for p in paths}.items()]
if not files:
    st.info("No statements found. Save your PDFs in one of the folders listed in `data/statement_folders.txt`.")
    st.stop()


@st.cache_data(show_spinner="Reading statement...")
def read_statement(name, content):
    """(transactions, None), or (None, reason) if the PDF can't be read."""
    try:
        return read_pdf(content, CACHE_DIR).assign(source=name), None
    except AnnualSummary:
        return None, None
    except ValueError as e:
        return None, str(e)


def load(files):
    frames = []
    for name, content in files:
        frame, problem = read_statement(name, content)
        if problem:
            st.warning(f"**{name}** is not included in your figures. {problem}")
        elif frame is not None:
            frames.append(frame)
    df = combine_accounts(frames)
    if df.empty:
        return df
    return add_categories(df).sort_values("date", kind="stable").reset_index(drop=True)


RULES_PATH = Path(__file__).parent / "data" / "category_rules.csv"
df = load(files)
if df.empty:
    st.error("No transactions could be parsed from the provided PDFs.")
    st.stop()
statement_df = apply_overrides(add_categories(df, load_user_rules(RULES_PATH)), load_overrides(OVERRIDES_FILE))
df = with_added_rows(count_paid_back(statement_df), load_added_rows(ADDED_ROWS_FILE))

# Savings, Barclaycard payments and transfers move money around, so they aren't income or spending.
view = df[~df["category"].isin(NON_SPENDING)]

def render_net_worth():
    snapshots = load_snapshots(NET_WORTH_FILE)
    automatic = statement_snapshots(statement_df[statement_df["account"] == BANK_ACCOUNT])
    combined = pd.concat([f for f in (automatic, snapshots) if not f.empty],
                         ignore_index=True)
    latest = latest_balances(combined)
    changes = monthly_change(combined)
    pensions = set(latest.loc[latest["type"] == PENSION, "account"])

    def show_total(column, label, skip, note):
        mine = changes[~changes["account"].isin(skip)]
        chg, pct, newer = total_change(mine)
        delta = None
        if len(mine) > newer:
            delta = f"{'-' if chg < 0 else '+'}£{abs(chg):,.2f}" + (f" ({pct:+.1f}%)" if pct is not None else "")
        column.metric(label, f"£{mine['balance'].sum():,.2f}", delta=delta, help=note + " The change is vs one "
                      "month ago, counting only accounts you were already tracking then.")
        return newer

    m1, m2, m3 = st.columns([1, 1, 2])
    if pensions:
        show_total(m1, "Available now", pensions, "Everything except your pensions.")
        newer = show_total(m2, "Including pension", set(), "Pensions are before any tax you pay when taking them.")
    else:
        newer = show_total(m1, "Net worth", set(), "All your accounts.")
    if newer:
        m3.caption(f"Change vs last month excludes {newer} account(s) with no balance recorded a month ago.")

    ss = st.session_state
    if "nw_message" in ss:
        message = ss.pop("nw_message")
        if message.startswith("Not added"):
            st.warning(message)
        else:
            st.toast(message)
    types = ACCOUNT_TYPES + sorted(set(snapshots["type"].dropna()) - set(ACCOUNT_TYPES))

    others = latest_balances(snapshots[snapshots["account"] != STATEMENT_ACCOUNT])
    if not others.empty:
        st.subheader("Update your other accounts")
        st.caption("Type the new balances and save them together. Leave a box empty if nothing has changed. "
                   f"{STATEMENT_ACCOUNT} isn't listed because it updates from your statements.")
        as_of = st.date_input("Balances as of", value=date.today(), key="nw_date", width=200)
        # A new version number empties the boxes again after saving.
        version = ss.setdefault("nw_version", 0)
        entry = st.data_editor(
            pd.DataFrame({"Account": others["account"], "Type": others["type"],
                          "Last balance": others["balance"].map(pounds), "Last updated": others["date"],
                          "New balance": ""}),
            hide_index=True, width="stretch", key=f"nw_entry_{version}",
            disabled=["Account", "Type", "Last balance", "Last updated"], column_config={
                "Last updated": st.column_config.DateColumn(format="DD/MM/YYYY"),
                "New balance": st.column_config.TextColumn(
                    "New balance ✏️", validate=r"^-?£?[0-9,]*(\.[0-9]{1,2})?$")})
        new = entry["New balance"].map(parse_balance).astype(float)
        filled = new.notna()
        if st.button("Save balances", disabled=not filled.any()):
            save_snapshots(add_balances(snapshots, pd.DataFrame({
                "date": pd.Timestamp(as_of), "account": entry["Account"][filled],
                "type": entry["Type"][filled], "balance": new[filled]})), NET_WORTH_FILE)
            ss["nw_version"] += 1
            ss["nw_message"] = f"Saved {filled.sum()} balance(s)."
            st.rerun()

    def add_account():
        name = ss["nw_new_name"].strip()
        kind = ss.get("nw_new_type", "").strip() if ss["nw_type"] == NEW_TYPE else ss["nw_type"]
        taken = {a.lower() for a in [STATEMENT_ACCOUNT, *others["account"]]}
        if not name or not kind:
            ss["nw_message"] = "Not added: give the account a name and a type."
        elif name.lower() in taken:
            ss["nw_message"] = f"Not added: you already have {name}."
        else:
            save_snapshots(add_balances(snapshots, pd.DataFrame([{
                "date": pd.Timestamp(ss["nw_new_date"]), "account": name, "type": kind,
                "balance": ss["nw_balance"]}])), NET_WORTH_FILE)
            ss["nw_message"] = f"Added {name}."
            ss["nw_new_name"] = ""
            ss["nw_balance"] = 0.0

    with st.expander("Add a new account", expanded=others.empty):
        f1, f2, f3, f4 = st.columns(4)
        f1.text_input("Account name", placeholder="e.g. Vanguard ISA", key="nw_new_name")
        if f2.selectbox("Type", types + [NEW_TYPE], key="nw_type") == NEW_TYPE:
            f2.text_input("New type name", placeholder="e.g. Premium Bonds", key="nw_new_type")
        f3.number_input("Balance (£)", step=100.0, format="%.2f", key="nw_balance")
        f4.date_input("As of", value=date.today(), key="nw_new_date")
        st.button("Add account", on_click=add_account)

    table = latest.merge(changes[["account", "previous", "change", "change_pct"]], on="account", how="left")
    table["date"] = table["date"].dt.date
    table = table.rename(columns={"date": "as of", "previous": "month ago",
                                  "change": "change", "change_pct": "change %"})

    table = table.astype(object).where(table.notna(), None)
    left, right = st.columns([3, 2])
    left.subheader("By account")
    left.dataframe(table, width="stretch", hide_index=True, column_config={
        "balance": st.column_config.NumberColumn(format="£%.2f"),
        "month ago": st.column_config.NumberColumn(format="£%.2f"),
        "change": st.column_config.NumberColumn(format="%+.2f"),
        "change %": st.column_config.NumberColumn(format="%+.1f%%")})
    by_type = latest.groupby("type", as_index=False)["balance"].sum()
    by_type = by_type[by_type["balance"] > 0]
    right.subheader("By type")
    if by_type.empty:
        right.write("No positive balances yet.")
    else:
        right.plotly_chart(px.pie(by_type, names="type", values="balance", hole=0.4),
                           use_container_width=True)

    history = balance_history(combined)
    if not history.empty:
        st.subheader("Net worth over time")
        view_by = st.radio("View", list(RESOLUTIONS), horizontal=True, key="nw_resolution",
                           label_visibility="collapsed")
        series = resample_history(history, view_by)
        area = series.reset_index(names="date").melt("date", var_name="account", value_name="balance")
        if view_by == "Monthly":
            fig = px.bar(area, x="date", y="balance", color="account")
            fig.update_xaxes(type="category")
        else:
            fig = px.area(area, x="date", y="balance", color="account")
        fig.update_xaxes(title=None)
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Interest and growth")
    st.caption("Growth is the change from the first to the latest recorded balance, so deposits and "
               "withdrawals count too. Enter each account's rate (% a year) to estimate interest.")
    rates = load_rates(RATES_FILE)
    growth = growth_summary(combined).merge(rates, on="account", how="left")
    est = estimated_interest(latest, rates).set_index("account")
    growth["per_year"] = growth["account"].map(est["per_year"])
    growth["since"] = growth["since"].dt.date
    edited_rates = st.data_editor(
        growth[["account", "since", "first", "balance", "change", "change_pct", "rate", "per_year"]],
        hide_index=True, width="stretch", key="nw_rates",
        disabled=["account", "since", "first", "balance", "change", "change_pct", "per_year"],
        column_config={
            "account": "account", "since": "tracked since",
            "first": st.column_config.NumberColumn("first balance", format="£%.2f"),
            "balance": st.column_config.NumberColumn("latest balance", format="£%.2f"),
            "change": st.column_config.NumberColumn("growth", format="%+.2f"),
            "change_pct": st.column_config.NumberColumn("growth %", format="%+.1f%%"),
            "rate": st.column_config.NumberColumn("rate % a year", min_value=0.0, max_value=100.0,
                                                  step=0.1, format="%.2f"),
            "per_year": st.column_config.NumberColumn("est. interest / year", format="£%.2f")})
    total_interest = est["per_year"].sum()
    i1, i2, i3 = st.columns([1, 1, 2])
    i1.metric("Est. interest / year", f"£{total_interest:,.2f}")
    i2.metric("Est. interest / month", f"£{total_interest / 12:,.2f}")
    if i3.button("Save rates"):
        save_rates(edited_rates[["account", "rate"]], RATES_FILE)
        st.rerun()

    if not snapshots.empty:
        with st.expander("Edit or delete recorded balances"):
            edited = st.data_editor(
                snapshots, num_rows="dynamic", hide_index=True, width="stretch",
                column_config={"date": st.column_config.DateColumn("date"),
                               "type": st.column_config.SelectboxColumn("type", options=types)})
            if st.button("Save changes"):
                save_snapshots(edited, NET_WORTH_FILE)
                st.rerun()


def render_month_grid():
    years = sorted(df["date"].dt.year.unique().tolist(), reverse=True)
    year = st.segmented_control("Year", years, default=years[0], key="grid_year",
                                label_visibility="collapsed") or years[0]
    grid, kinds = monthly_grid(df, year, NON_SPENDING)
    looks = {
        "heading": "font-weight:700;background:#fdf5f8;",
        "income": "color:#2f7a4f;",
        "outcome": "color:#b03a56;",
        "income total": "font-weight:700;color:#2f7a4f;background:#eef7f1;",
        "outcome total": "font-weight:700;color:#b03a56;background:#fcf0f3;",
        "left over": "font-weight:700;background:#f7e9c8;",
        "not counted": "color:#8a7478;"}

    st.html(html_table(grid, row_styles=[looks[k] for k in kinds], column_styles={"Total": "font-weight:700;"},
                       headings={i for i, k in enumerate(kinds) if k == "heading"}, decimals=0))
    if "not counted" in kinds:
        st.caption("The grey rows at the bottom are not part of the totals. "
                   "Payments to Barclaycard (Credit Card) are there because the purchases themselves are counted, "
                   "from its statements. For your other credit cards, the payments count as outcome.")
    if "statement" in df:
        issued = pd.to_datetime(df["statement"].dropna().str.split("-", n=1).str[1].unique())
        loaded = sorted(d for d in issued if d.year == year)
        st.caption("Barclaycard statements loaded for this year: "
                   + (", ".join(f"{d:%b}" for d in loaded) or "none") + ".")
        missing = missing_statements(issued, pd.Timestamp.today())
        bank_until = statement_df.loc[statement_df["account"] == BANK_ACCOUNT, "date"].max()
        st.caption(("**Barclaycard statements still to add: " + ", ".join(m.strftime('%b %Y') for m in missing) + ".** "
                    if missing else "Barclaycard is up to date. ")
                   + f"Santander goes up to {bank_until:%d %b %Y}.")
    st.download_button("Download this table (CSV)", grid.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"months_{year}.csv", mime="text/csv",
                       help="Opens in Google Sheets, Excel or Numbers.")
    return year


def render_sheet_changes(year):
    # A new version number gives the editors fresh keys, so saved edits are not applied twice.
    ss = st.session_state
    version = ss.setdefault("sheet_version", 0)
    if "sheet_message" in ss:
        st.success(ss.pop("sheet_message"))

    in_year = statement_df[statement_df["date"].dt.year == year]
    unsure = in_year[in_year["category"].isin(UNSURE) & ~in_year["edited"]]
    with st.expander(f"Payments to check ({len(unsure)})", expanded=not unsure.empty):
        st.caption("It isn't clear what these were for. If the name under Row is fine, tick OK. Otherwise "
                   "double-click it and pick another from the list. Then save. "
                   "**If someone paid you back,** pick what it was for, such as Eating Out, and it comes off that "
                   "row instead of counting as income. "
                   "To undo a saved name, show every payment and clear it. "
                   f"Use {', '.join(sorted(NON_SPENDING))} to leave a payment out of the totals.")
        show_all = st.toggle("Show every payment this year, not only the unclear ones", key="sheet_show_all")
        rows = in_year if show_all else unsure
        table = sheet_rows(rows)[["Date", "Description", "Money in", "Money out", "Category"]]
        table = table.rename(columns={"Category": "Row"})
        table.index = rows.index[::-1]
        money = ["Money in", "Money out"]
        table[money] = table[money].apply(lambda c: c.map(pounds))
        if not show_all:
            table["OK"] = False
        editor_key = f"sheet_check_{year}_{show_all}_{version}"
        names = sorted({"Other", *df["category"], *(c for c, _ in RULES + CARD_RULES), *NON_SPENDING,
                        *load_row_names(ROW_NAMES_FILE)}, key=str.lower)

        def add_option():
            name = save_row_name(ROW_NAMES_FILE, ss["sheet_new_name"], names)
            if not name:
                return
            # A longer list redraws the table, so carry over choices that aren't saved yet.
            draft = ss.setdefault("sheet_draft", {}).setdefault((year, show_all), {})
            for position, cells in ss.get(editor_key, {}).get("edited_rows", {}).items():
                draft.setdefault(table.index[int(position)], {}).update(cells)
            ss["sheet_version"] += 1
            ss["sheet_new_name"] = ""
            ss["sheet_message"] = f"“{name}” is in the list."

        n1, n2 = st.columns([3, 1], vertical_alignment="bottom")
        n1.text_input("Not in the list? Add a name", key="sheet_new_name", placeholder="e.g. Gifts")
        n2.button("Add to list", on_click=add_option)

        shown = table.copy()
        for row, cells in ss.get("sheet_draft", {}).get((year, show_all), {}).items():
            for column, value in cells.items():
                if row in shown.index and column in shown:
                    shown.at[row, column] = value
        shaded = shown.style.map(lambda v: "" if v else f"background-color: {EMPTY}", subset=money)
        edited = st.data_editor(
            shaded, hide_index=True, width="stretch", key=editor_key,
            disabled=["Date", "Description", "Money in", "Money out"], column_config={
                "Date": st.column_config.DateColumn(format="DD/MM/YYYY", width="small"),
                "Description": st.column_config.TextColumn(width="large"),
                "Row": st.column_config.SelectboxColumn("Row ✏️", options=names, width="medium"),
                "OK": st.column_config.CheckboxColumn("OK", help="Keep this name", width="small")})
        new = edited["Row"].fillna("").str.strip()
        same_company = not show_all and st.checkbox(
            "When I change a name, use it for every card payment from that company", value=True,
            key="sheet_same_company", help="Applies to past payments and to statements you add later.")
        save_all = False
        if show_all:
            changed = new[new != table["Row"]]
            save = st.button("Save names", disabled=changed.empty)
        else:
            new = new.where(new != "", table["Row"])
            changed = new[(new != table["Row"]) | edited["OK"].fillna(False).astype(bool)]
            b1, b2, _ = st.columns([1, 2, 3])
            save = b1.button("Save names", disabled=changed.empty)
            save_all = b2.button(f"Save all {len(new)} as shown", disabled=new.empty)
        if save or save_all:
            if save_all:
                changed = new
            keys = transaction_keys(statement_df.loc[changed.index])
            save_overrides(OVERRIDES_FILE, dict(zip(keys, changed)))
            if same_company:
                for i, name in changed[changed != table["Row"].loc[changed.index]].items():
                    merchant = card_merchant(statement_df.at[i, "description"])
                    # Very short names such as "HM" would match unrelated payments.
                    if statement_df.at[i, "account"] == CARD_ACCOUNT and len(merchant) >= 5:
                        save_user_rule(RULES_PATH, merchant, name)
            ss["sheet_version"] += 1
            ss["sheet_message"] = f"Saved {len(changed)} payment(s)."
            ss.get("sheet_draft", {}).pop((year, show_all), None)
            st.rerun()

    with st.expander(f"Add your own rows for {year}"):
        st.caption("For anything that isn't in your statements, such as cash. Type in the empty line, put an "
                   "amount under each month, then save. These amounts count in the totals.")
        own_rows = added_rows_grid(load_added_rows(ADDED_ROWS_FILE), year)
        own_rows[MONTHS] = own_rows[MONTHS].apply(lambda c: c.map(pounds)).astype(str)
        own = st.data_editor(
            own_rows, num_rows="dynamic", hide_index=True,
            width="stretch", key=f"sheet_own_{year}_{version}", column_config={
                "Row": st.column_config.TextColumn("Row name", default=""),
                "Type": st.column_config.SelectboxColumn(options=["Outcome", "Income"], default="Outcome"),
                **{m: st.column_config.TextColumn(default="", validate=r"^£?[0-9,]*(\.[0-9]{1,2})?$")
                   for m in MONTHS}})
        if st.button("Save rows"):
            skipped = save_added_rows(ADDED_ROWS_FILE, own, year)
            ss["sheet_version"] += 1
            ss["sheet_message"] = "Saved your rows." + (
                f" {skipped} without a name or amount were left out." if skipped else "")
            st.rerun()


def render_transactions():
    f1, f2, f3, f4 = st.columns([2, 2, 3, 3])
    months = period_labels(df["date"], "Month")
    month = f1.selectbox("Month", ["All months"] + sorted(months.unique(), reverse=True), key="sheet_month")
    kind = f2.selectbox("Show", ["Income and outcome", "Income only", "Outcome only"], key="sheet_kind")
    picked = f3.multiselect("Categories", sorted(df["category"].unique()), key="sheet_cats",
                            placeholder="All categories")
    search = f4.text_input("Search description", key="sheet_search", placeholder="e.g. Tesco").strip()
    show_internal = st.checkbox("Show savings, Barclaycard payments & internal transfers", value=True,
                                key="sheet_internal")

    rows = df
    if month != "All months":
        rows = rows[months == month]
    if kind != "Income and outcome":
        rows = rows[rows["type"] == ("in" if kind == "Income only" else "out")]
    if picked:
        rows = rows[rows["category"].isin(picked)]
    if search:
        rows = rows[rows["description"].str.contains(search, case=False, regex=False)]
    internal = rows["category"].isin(NON_SPENDING)
    if not show_internal:
        rows = rows[~internal]
        internal = internal[~internal]

    sheet = sheet_rows(rows)
    counted = sheet_rows(rows[~internal])
    money_in, money_out = counted["Money in"].sum(), counted["Money out"].sum()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Money in", f"£{money_in:,.2f}")
    c2.metric("Money out", f"£{money_out:,.2f}")
    c3.metric("Left over", f"{'-' if money_in < money_out else ''}£{abs(money_in - money_out):,.2f}")
    c4.metric("Rows", f"{len(sheet):,}")
    if internal.any():
        st.caption(f"The totals leave out {internal.sum():,} savings, Barclaycard payment and transfer rows, "
                   "as the Dashboard does. Those rows are still listed below.")
    if sheet.empty:
        st.info("No transactions match these filters.")
        return

    orders = {"Newest first": ("Date", False), "Oldest first": ("Date", True),
              "Biggest money in": ("Money in", False), "Biggest money out": ("Money out", False)}
    column, ascending = orders[st.selectbox("Sort by", list(orders), key="sheet_sort")]
    sheet = sheet.sort_values(column, ascending=ascending, kind="stable")
    st.html(html_table(sheet, height=650, column_styles={
        "Money in": "color:#2f7a4f;background:#eef7f1;", "Money out": "color:#b03a56;background:#fcf0f3;"}))
    st.download_button("Download these rows (CSV)", sheet.to_csv(index=False).encode("utf-8-sig"),
                       file_name="transactions.csv", mime="text/csv",
                       help="Opens in Google Sheets, Excel or Numbers.")


if page == "Sheet":
    render_sheet_changes(render_month_grid())
    with st.expander("See every transaction"):
        render_transactions()
    st.stop()
if page == "Net worth":
    render_net_worth()
    st.stop()

INCOME_COLOUR, OUTCOME_COLOUR = "#1a6e45", "#d9728f"  # told apart with red-green colour blindness too


def simple_chart(fig, height):
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=8, b=0), plot_bgcolor="rgba(0,0,0,0)",
                      legend=dict(title=None, orientation="h", y=1.02, yanchor="bottom", x=0), bargap=0.3)
    fig.update_xaxes(title=None, fixedrange=True)
    fig.update_yaxes(title=None, fixedrange=True)
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})


def income_outcome_chart(table, height, labels=False):
    """Paired bars; `table` has the columns name, Income and Outcome."""
    long = table.melt("name", ["Income", "Outcome"], var_name="type", value_name="amount")
    fig = px.bar(long, x="name", y="amount", color="type", barmode="group",
                 text=long["amount"].map(lambda v: f"£{v / 1000:,.0f}k") if labels else None,
                 color_discrete_map={"Income": INCOME_COLOUR, "Outcome": OUTCOME_COLOUR})
    fig.update_traces(hovertemplate="%{x}: £%{y:,.0f}", textposition="outside", cliponaxis=False)
    fig.update_xaxes(type="category")
    fig.update_yaxes(tickprefix="£", tickformat=",.0f", nticks=4, gridcolor="#efe3df", visible=not labels)
    simple_chart(fig, height)


def render_dashboard():
    pick, when = st.columns([1, 2])
    by = pick.segmented_control("Show", ["Month", "Year"], default="Month", key="dash_by", width="stretch",
                                label_visibility="collapsed") or "Month"
    freq = {"Month": "M", "Year": "Y"}[by]
    today = pd.Timestamp.today()
    options = sorted(view["date"].dt.to_period(freq).unique(), reverse=True)
    last_month = today.to_period("M") - 1
    start = options.index(last_month) if by == "Month" and last_month in options else 0

    def label(period):
        name = period.strftime("%B %Y" if by == "Month" else "%Y")
        return f"{name} so far" if period == today.to_period(freq) else name

    chosen = when.selectbox("Period", options, index=start, format_func=label, key=f"dash_pick_{by}",
                            label_visibility="collapsed")
    now, before = compare_periods(view, chosen)

    def total(rows, kind):
        return rows.loc[rows["type"] == kind, "amount"].sum()

    income, outcome = total(now, "in"), total(now, "out")
    figures = {"Income": income, "Outcome": outcome, "Left over": income - outcome}
    versus = (chosen - 1).strftime("%B" if by == "Month" else "%Y")
    if before is not None:
        was_in, was_out = total(before, "in"), total(before, "out")
        was = {"Income": was_in, "Outcome": was_out, "Left over": was_in - was_out}
    for column, (name, value) in zip(st.columns(3), figures.items()):
        delta = None if before is None else f"{pounds(value - was[name], 0)} vs {versus}"
        column.metric(name, pounds(value, 0), delta=delta,
                      delta_color="inverse" if name == "Outcome" else "normal")
    if before is not None and chosen == today.to_period(freq):
        st.caption(f"Compared with the same part of {versus}.")

    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Where your money went")
        spent = top_categories(now)
        if spent.empty:
            st.write("Nothing spent.")
        else:
            fig = px.bar(spent[::-1], x="amount", y="category", orientation="h",
                         text=spent["amount"][::-1].map(lambda v: pounds(v, 0)),
                         color_discrete_sequence=[OUTCOME_COLOUR])
            fig.update_traces(textposition="outside", cliponaxis=False, hovertemplate="%{y}: £%{x:,.2f}")
            fig.update_xaxes(visible=False, range=[0, spent["amount"].max() * 1.18])
            simple_chart(fig, 34 * len(spent) + 20)
    with right:
        st.subheader(f"What changed since {versus}")
        changes = pd.DataFrame() if before is None else category_changes(now, before)
        if changes.empty:
            st.write("Nothing to compare with.")
        for c in changes.itertuples():
            word = "more" if c.change > 0 else "less"
            st.markdown(f"{'↑' if c.change > 0 else '↓'} **{pounds(abs(c.change), 0)} {word}** on {c.category}")

    st.subheader("Last 12 months")
    months = income_outcome(view, "Month").tail(12)
    months["name"] = [pd.Period(m).strftime("%b %y") for m in months["period"]]
    income_outcome_chart(months, 260)

    st.subheader("Year by year")
    years = income_outcome(view, "Year")
    first = view["date"].min()
    years["name"] = [f"{y} so far" if y == str(today.year) else
                     f"{y} (from {first:%b})" if y == str(first.year) and first.month > 1 else y
                     for y in years["period"]]
    income_outcome_chart(years, 260, labels=True)



render_dashboard()
