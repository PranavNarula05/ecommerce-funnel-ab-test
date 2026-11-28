"""Tiny helper: run every '-- name: xxx' query in a .sql file and return the results as DataFrames."""
import re
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "ecommerce.db"
OUT = ROOT / "outputs"


def run_sql_file(sql_file: Path, save_csv: bool = True) -> dict:
    text = sql_file.read_text()
    # split the file at each "-- name: something" line
    parts = re.split(r"^-- name:\s*(\w+)\s*$", text, flags=re.M)
    queries = dict(zip(parts[1::2], parts[2::2]))
    results = {}
    with sqlite3.connect(DB_PATH) as con:
        for name, sql in queries.items():
            df = pd.read_sql_query(sql, con)
            results[name] = df
            if save_csv:
                df.to_csv(OUT / f"{name}.csv", index=False)
    return results
