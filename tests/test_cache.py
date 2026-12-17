import pandas as pd
import pytest

from expense_tracker import cache


def test_pdf_is_read_once_and_problems_are_not_remembered(tmp_path, monkeypatch):
    calls = []

    def fake(source):
        calls.append(1)
        if source.read() == b"bad":
            raise ValueError("nope")
        return pd.DataFrame({"amount": [1.5]})

    monkeypatch.setattr(cache.parser, "parse_pdf", fake)
    first, again = cache.read_pdf(b"good", tmp_path), cache.read_pdf(b"good", tmp_path)
    assert first.equals(again) and len(calls) == 1
    for _ in range(2):
        with pytest.raises(ValueError):
            cache.read_pdf(b"bad", tmp_path)
    assert len(calls) == 3
    next(tmp_path.glob("*.pkl")).write_bytes(b"broken")
    assert cache.read_pdf(b"good", tmp_path).equals(first)
