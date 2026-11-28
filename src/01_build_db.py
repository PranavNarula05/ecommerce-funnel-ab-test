"""
Step 1: load the two raw CSV files into one SQLite database (data/ecommerce.db).

Why SQLite? It is a full SQL database stored in a single file. No server to install,
and Python ships with it (the `sqlite3` module). Other projects can reuse the same file.

Tables created:
  events     - RetailRocket clickstream (one row per view / addtocart / transaction)
  sessions   - events grouped into browsing sessions (30-minute inactivity rule), built in SQL
  hillstrom  - MineThatData e-mail experiment (one row per customer, randomly assigned)

Run:  .venv\\Scripts\\python src\\01_build_db.py
"""
import sqlite3
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]          # project folder
RAW = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "ecommerce.db"
SQL_DIR = ROOT / "sql"


def main():
    t0 = time.time()
    if DB_PATH.exists():
        DB_PATH.unlink()                             # rebuild from scratch every time
    con = sqlite3.connect(DB_PATH)

    # ---------- 1. RetailRocket events ----------
    ev = pd.read_csv(RAW / "events.csv")
    print(f"events.csv: {len(ev):,} rows, columns = {list(ev.columns)}")

    # timestamp is Unix time in MILLISECONDS -> convert to a readable UTC datetime
    ev["event_time"] = pd.to_datetime(ev["timestamp"], unit="ms").dt.strftime("%Y-%m-%d %H:%M:%S")
    ev = ev.rename(columns={"timestamp": "ts_ms", "visitorid": "visitor_id",
                            "itemid": "item_id", "transactionid": "transaction_id"})

    # Data quality checks (print them so they can go in the README)
    dupes = ev.duplicated().sum()
    print(f"  exact duplicate rows: {dupes:,} (dropped)")
    ev = ev.drop_duplicates()
    print(f"  event types: {ev['event'].value_counts().to_dict()}")

    ev[["ts_ms", "event_time", "visitor_id", "event", "item_id", "transaction_id"]].to_sql(
        "events", con, index=False, chunksize=100_000)
    # Indexes make the GROUP BY / window queries much faster
    con.execute("CREATE INDEX idx_events_visitor_ts ON events(visitor_id, ts_ms)")
    con.execute("CREATE INDEX idx_events_event ON events(event)")

    # ---------- 2. Sessions (built with SQL window functions) ----------
    con.executescript((SQL_DIR / "00_build_sessions.sql").read_text())
    n_sess = con.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    print(f"sessions table: {n_sess:,} sessions")

    # ---------- 3. Hillstrom e-mail experiment ----------
    hs = pd.read_csv(RAW / "hillstrom.csv")
    print(f"hillstrom.csv: {len(hs):,} rows, arms = {hs['segment'].value_counts().to_dict()}")
    hs.insert(0, "customer_id", range(1, len(hs) + 1))  # the file has no ID column, so add one
    hs.to_sql("hillstrom", con, index=False)

    con.commit()
    con.execute("VACUUM")
    con.close()
    print(f"Saved {DB_PATH}  ({DB_PATH.stat().st_size / 1e6:.0f} MB) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
