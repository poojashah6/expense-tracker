"""Read-only HTML tables. Streamlit's own tables print "None" in empty cells; these shade them instead."""
from html import escape

import pandas as pd

EMPTY = "#faf8f7"  # barely visible next to the white cells
LINE = "1px solid #f3e6ea"


def pounds(value, decimals=2) -> str:
    if pd.isna(value):
        return ""
    text = f"{abs(value):,.{decimals}f}"
    return f"{'-' if value < 0 and float(text.replace(',', '')) else ''}£{text}"


def html_table(df, row_styles=None, column_styles=None, headings=(), decimals=2, height=None) -> str:
    """Numbers are shown as pounds on the right. `headings` are row positions spanning the full width."""
    row_styles, column_styles = row_styles or [""] * len(df), column_styles or {}
    numeric = {c for c in df if pd.api.types.is_numeric_dtype(df[c])}

    def cell(tag, text, style):
        return f'<{tag} style="padding:6px 10px;border-bottom:{LINE};{style}">{text}</{tag}>'

    head = "".join(cell("th", escape(str(c)), "position:sticky;top:0;background:#f8e8ee;font-weight:600;"
                        + ("left:0;z-index:2;" if i == 0 else "z-index:1;")
                        + f"text-align:{'right' if c in numeric else 'left'};")
                   for i, c in enumerate(df.columns))
    body = []
    for n, values in enumerate(df.itertuples(index=False, name=None)):
        if n in headings:
            # The first cell sticks on its own so the label stays visible when scrolling sideways.
            body.append("<tr>" + cell("td", escape(str(values[0])), f"position:sticky;left:0;{row_styles[n]}")
                        + f'<td colspan="{len(values) - 1}" style="border-bottom:{LINE};{row_styles[n]}"></td></tr>')
            continue
        cells = []
        for i, (column, value) in enumerate(zip(df.columns, values)):
            style = "background:#ffffff;" + row_styles[n] + column_styles.get(column, "")
            if pd.isna(value):
                text, style = "", f"background:{EMPTY};"
            elif column in numeric:
                text, style = pounds(value, decimals), style + "text-align:right;white-space:nowrap;"
            elif isinstance(value, pd.Timestamp):
                text, style = f"{value:%d/%m/%Y}", style + "white-space:nowrap;"
            else:
                text = escape(str(value))
            if i == 0:
                style += "position:sticky;left:0;white-space:nowrap;"
            cells.append(cell("td", text, style))
        body.append("<tr>" + "".join(cells) + "</tr>")
    limit = f"max-height:{height}px;" if height else ""
    return (f'<div style="overflow:auto;{limit}border:1px solid #f0c6d3;border-radius:12px;">'
            '<table style="width:100%;border-collapse:separate;border-spacing:0;font-size:14px;margin:0;">'
            f"<thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>")
