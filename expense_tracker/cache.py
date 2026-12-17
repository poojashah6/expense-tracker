"""Remembers statements that have been read, so restarting doesn't parse every PDF again."""
import hashlib
import io
import pickle
from pathlib import Path

import pandas as pd

from expense_tracker import barclaycard, parser

# Changing how statements are read makes everything remembered so far out of date.
VERSION = hashlib.sha256(b"".join(Path(m.__file__).read_bytes() for m in (parser, barclaycard))).hexdigest()[:12]


def read_pdf(content: bytes, folder: Path) -> pd.DataFrame:
    """parse_pdf with its result kept in `folder`. Problems aren't kept: ValueErrors pass through."""
    path = folder / f"{hashlib.sha256(content).hexdigest()[:32]}-{VERSION}.pkl"
    try:
        return pickle.loads(path.read_bytes())
    except Exception:  # missing, damaged, or saved by another pandas version: read the PDF again
        pass
    df = parser.parse_pdf(io.BytesIO(content))
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.pkl"):
        if not old.stem.endswith(VERSION):
            old.unlink(missing_ok=True)
    path.write_bytes(pickle.dumps(df))
    return df
