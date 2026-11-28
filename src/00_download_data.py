r"""
Step 0: download the two public datasets into data/raw/.

1. RetailRocket e-commerce events (real clickstream, May-Sep 2015, ~94 MB)
   Original: https://www.kaggle.com/datasets/retailrocket/ecommerce-dataset
   Mirror used here (no Kaggle login needed): Hugging Face DanielKiani/RetailRocket-Recommender-Data
2. Kevin Hillstrom / MineThatData E-Mail Analytics Challenge (real randomized e-mail test, 64,000 customers)
   https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html

Run:  .venv\Scripts\python src\00_download_data.py
"""
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
FILES = {
    "events.csv": "https://huggingface.co/datasets/DanielKiani/RetailRocket-Recommender-Data/resolve/main/"
                  "data/RetailRocket-Recommender-Data/data/events.csv",
    "hillstrom.csv": "http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv",
}
EXPECTED_ROWS = {"events.csv": 2_756_101, "hillstrom.csv": 64_000}

RAW.mkdir(parents=True, exist_ok=True)
for name, url in FILES.items():
    dest = RAW / name
    if not dest.exists():
        print(f"Downloading {name} ...")
        urllib.request.urlretrieve(url, dest)
    with open(dest, encoding="utf-8") as f:
        rows = sum(1 for _ in f) - 1          # minus the header line
    status = "OK" if rows == EXPECTED_ROWS[name] else "UNEXPECTED ROW COUNT"
    print(f"{name}: {rows:,} rows  [{status}]")
