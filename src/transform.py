"""
transform.py — Data Cleaning & Preparation
Applies Pandas transformations to raw World Bank data:
  - Removes nulls and duplicates
  - Type validation and casting
  - Outlier flagging
  - Normalization (min-max) for ML readiness
  - Saves cleaned CSV to /data/processed/
"""

import os
import logging
import pandas as pd
import numpy as np
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROCESSED_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "processed")


def transform(records: list[dict]) -> pd.DataFrame:
    """
    Clean and prepare raw records. Returns a clean DataFrame.
    """
    logger.info(f"Transforming {len(records)} raw records...")

    df = pd.DataFrame(records)

    # ── 1. Basic type enforcement ────────────────────────────────────────────
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["country_code"] = df["country_code"].str.upper().str.strip()
    df["country_name"] = df["country_name"].str.strip()
    df["indicator_code"] = df["indicator_code"].str.strip()
    df["fetched_at"] = pd.to_datetime(df["fetched_at"])

    logger.info(f"After type enforcement: {len(df)} rows")

    # ── 2. Drop rows with missing critical fields ────────────────────────────
    before = len(df)
    df.dropna(subset=["value", "year", "country_code", "indicator_code"], inplace=True)
    logger.info(f"Dropped {before - len(df)} rows with null values. Remaining: {len(df)}")

    # ── 3. Remove duplicates ─────────────────────────────────────────────────
    before = len(df)
    df.drop_duplicates(subset=["country_code", "indicator_code", "year"], keep="last", inplace=True)
    logger.info(f"Dropped {before - len(df)} duplicate rows. Remaining: {len(df)}")

    # ── 4. Filter to valid year range ────────────────────────────────────────
    df = df[(df["year"] >= 2000) & (df["year"] <= 2023)]

    # ── 5. Outlier flagging (IQR method per indicator) ───────────────────────
    df["is_outlier"] = False
    for indicator in df["indicator_code"].unique():
        mask = df["indicator_code"] == indicator
        q1 = df.loc[mask, "value"].quantile(0.25)
        q3 = df.loc[mask, "value"].quantile(0.75)
        iqr = q3 - q1
        outlier_mask = mask & (
            (df["value"] < (q1 - 3 * iqr)) | (df["value"] > (q3 + 3 * iqr))
        )
        df.loc[outlier_mask, "is_outlier"] = True

    n_outliers = df["is_outlier"].sum()
    logger.info(f"Flagged {n_outliers} outliers (kept in dataset, flagged for analysis)")

    # ── 6. Normalize values per indicator (min-max, 0–1) ────────────────────
    df["value_normalized"] = np.nan
    for indicator in df["indicator_code"].unique():
        mask = df["indicator_code"] == indicator
        col = df.loc[mask, "value"]
        min_val, max_val = col.min(), col.max()
        if max_val != min_val:
            df.loc[mask, "value_normalized"] = (col - min_val) / (max_val - min_val)
        else:
            df.loc[mask, "value_normalized"] = 0.0

    df["value_normalized"] = df["value_normalized"].round(6)

    # ── 7. Round original value ──────────────────────────────────────────────
    df["value"] = df["value"].round(4)

    # ── 8. Add a load_date column ────────────────────────────────────────────
    df["load_date"] = datetime.utcnow().date()

    logger.info(f"Transformation complete. Final shape: {df.shape}")
    return df.reset_index(drop=True)


def save_processed(df: pd.DataFrame) -> str:
    """Save cleaned DataFrame to /data/processed/ as CSV."""
    os.makedirs(PROCESSED_DIR, exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filepath = os.path.join(PROCESSED_DIR, f"economic_data_{timestamp}.csv")
    df.to_csv(filepath, index=False)
    logger.info(f"Saved processed data to: {filepath}")
    return filepath


if __name__ == "__main__":
    # Quick test with mock data
    mock = [
        {
            "country_name": "Germany", "country_code": "DEU",
            "indicator_code": "NY.GDP.PCAP.CD", "indicator_name": "GDP per capita (current US$)",
            "year": 2020, "value": 46745.9, "fetched_at": datetime.utcnow().isoformat()
        },
        {
            "country_name": "Germany", "country_code": "DEU",
            "indicator_code": "NY.GDP.PCAP.CD", "indicator_name": "GDP per capita (current US$)",
            "year": 2021, "value": None,  # should be dropped
            "fetched_at": datetime.utcnow().isoformat()
        },
    ]
    df = transform(mock)
    print(df)
