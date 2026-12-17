import pandas as pd

from expense_tracker.tables import EMPTY, html_table, pounds


def test_pounds():
    assert pounds(1234.5) == "£1,234.50" and pounds(-3.2, 0) == "-£3" and pounds(-0.2, 0) == "£0"
    assert pounds(float("nan")) == ""


def test_empty_cells_are_shaded_and_text_is_escaped():
    html = html_table(pd.DataFrame({"Name": ["<b>A</b>", "B"], "In": [1.0, None]}))
    assert "&lt;b&gt;A" in html and "<b>" not in html
    assert html.count(EMPTY) == 1
    assert "None" not in html and "nan" not in html
