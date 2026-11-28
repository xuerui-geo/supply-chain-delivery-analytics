"""Download (if needed) and prepare the DataCo Smart Supply Chain dataset.

Source: Constante, Silva & Pereira (2019), "DataCo SMART SUPPLY CHAIN FOR BIG DATA ANALYSIS",
Mendeley Data, v5, doi:10.17632/8gx2fvg2k6.5, CC BY 4.0.

* Verifies the SHA-256 published by Mendeley.
* Drops personal fields (customer names, email, password, street) and the product image URL.
* Writes data/raw/orders.parquet with snake_case column names and parsed timestamps.

Usage:  python src/prepare_data.py
"""
import hashlib
import urllib.request
from pathlib import Path

import pandas as pd

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
CSV = RAW / "DataCoSupplyChainDataset.csv"
URL = ("https://data.mendeley.com/public-files/datasets/8gx2fvg2k6/files/"
       "72784be5-36d3-44fe-b75d-0edbf1999f65/file_downloaded")
SHA256 = "fa6d022ed437155e1a2f0378710602848703c8a7f203f7ff5d77805bf8480aa6"
DROP = ["Customer Email", "Customer Fname", "Customer Lname", "Customer Password", "Customer Street",
        "Product Image", "Product Description"]

if not CSV.exists():
    print("downloading 96 MB from Mendeley Data ...")
    urllib.request.urlretrieve(URL, CSV)
digest = hashlib.sha256(CSV.read_bytes()).hexdigest()
assert digest == SHA256, f"checksum mismatch: {digest}"

df = pd.read_csv(CSV, encoding="latin-1")
df = df.drop(columns=DROP)
df.columns = [c.strip().lower().replace(" (dateorders)", "").replace("(", "").replace(")", "")
              .replace(" ", "_") for c in df.columns]
df["order_date"] = pd.to_datetime(df["order_date"], format="%m/%d/%Y %H:%M")
df["shipping_date"] = pd.to_datetime(df["shipping_date"], format="%m/%d/%Y %H:%M")
df.to_parquet(RAW / "orders.parquet", index=False)
print(f"wrote orders.parquet: {len(df):,} rows, {df.shape[1]} columns")
print(list(df.columns))
