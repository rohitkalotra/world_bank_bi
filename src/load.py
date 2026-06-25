"""
load.py — PostgreSQL Loader
Creates the schema (if not exists) and upserts cleaned data.

Schema:
  countries      — one row per country
  indicators     — one row per indicator
  economic_data  — fact table: country × indicator × year → value
"""

import os
import logging
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def get_connection():
    """Return a psycopg2 connection using .env credentials."""
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        dbname=os.getenv("DB_NAME", "world_bank_bi"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", ""),
    )


# ── DDL ──────────────────────────────────────────────────────────────────────

CREATE_COUNTRIES = """
CREATE TABLE IF NOT EXISTS countries (
    country_code  CHAR(3)      PRIMARY KEY,
    country_name  VARCHAR(100) NOT NULL
);
"""

CREATE_INDICATORS = """
CREATE TABLE IF NOT EXISTS indicators (
    indicator_code VARCHAR(30)  PRIMARY KEY,
    indicator_name VARCHAR(200) NOT NULL
);
"""

CREATE_ECONOMIC_DATA = """
CREATE TABLE IF NOT EXISTS economic_data (
    id                SERIAL PRIMARY KEY,
    country_code      CHAR(3)        NOT NULL REFERENCES countries(country_code),
    indicator_code    VARCHAR(30)    NOT NULL REFERENCES indicators(indicator_code),
    year              SMALLINT       NOT NULL,
    value             NUMERIC(20, 4),
    value_normalized  NUMERIC(10, 6),
    is_outlier        BOOLEAN        DEFAULT FALSE,
    load_date         DATE,
    fetched_at        TIMESTAMP,
    UNIQUE (country_code, indicator_code, year)
);
"""

CREATE_INDEX = """
CREATE INDEX IF NOT EXISTS idx_econ_country_year
    ON economic_data (country_code, year);
CREATE INDEX IF NOT EXISTS idx_econ_indicator_year
    ON economic_data (indicator_code, year);
"""


def create_schema(conn):
    """Create all tables if they don't exist."""
    with conn.cursor() as cur:
        cur.execute(CREATE_COUNTRIES)
        cur.execute(CREATE_INDICATORS)
        cur.execute(CREATE_ECONOMIC_DATA)
        cur.execute(CREATE_INDEX)
    conn.commit()
    logger.info("Schema ready (tables created or already exist)")


def upsert_countries(conn, df: pd.DataFrame):
    """Upsert unique countries."""
    countries = df[["country_code", "country_name"]].drop_duplicates("country_code").values.tolist()
    sql = """
        INSERT INTO countries (country_code, country_name)
        VALUES %s
        ON CONFLICT (country_code) DO UPDATE
            SET country_name = EXCLUDED.country_name;
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, countries)
    conn.commit()
    logger.info(f"Upserted {len(countries)} countries")


def upsert_indicators(conn, df: pd.DataFrame):
    """Upsert unique indicators."""
    indicators = df[["indicator_code", "indicator_name"]].drop_duplicates("indicator_code").values.tolist()
    sql = """
        INSERT INTO indicators (indicator_code, indicator_name)
        VALUES %s
        ON CONFLICT (indicator_code) DO UPDATE
            SET indicator_name = EXCLUDED.indicator_name;
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, indicators)
    conn.commit()
    logger.info(f"Upserted {len(indicators)} indicators")


def upsert_economic_data(conn, df: pd.DataFrame):
    """Upsert fact table rows. Uses ON CONFLICT to handle re-runs."""
    cols = ["country_code", "indicator_code", "year", "value",
            "value_normalized", "is_outlier", "load_date", "fetched_at"]

    rows = [
        (
            row["country_code"],
            row["indicator_code"],
            int(row["year"]),
            float(row["value"]) if pd.notna(row["value"]) else None,
            float(row["value_normalized"]) if pd.notna(row["value_normalized"]) else None,
            bool(row["is_outlier"]),
            row["load_date"],
            row["fetched_at"],
        )
        for _, row in df.iterrows()
    ]

    sql = """
        INSERT INTO economic_data
            (country_code, indicator_code, year, value, value_normalized, is_outlier, load_date, fetched_at)
        VALUES %s
        ON CONFLICT (country_code, indicator_code, year) DO UPDATE SET
            value             = EXCLUDED.value,
            value_normalized  = EXCLUDED.value_normalized,
            is_outlier        = EXCLUDED.is_outlier,
            load_date         = EXCLUDED.load_date,
            fetched_at        = EXCLUDED.fetched_at;
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, rows, page_size=500)
    conn.commit()
    logger.info(f"Upserted {len(rows)} economic_data rows")


def load(df: pd.DataFrame):
    """Full load: connect → schema → upsert all tables."""
    conn = get_connection()
    try:
        create_schema(conn)
        upsert_countries(conn, df)
        upsert_indicators(conn, df)
        upsert_economic_data(conn, df)
        logger.info("Load complete.")
    finally:
        conn.close()


if __name__ == "__main__":
    # Quick connectivity test
    try:
        conn = get_connection()
        logger.info("PostgreSQL connection successful!")
        create_schema(conn)
        conn.close()
    except Exception as e:
        logger.error(f"Connection failed: {e}")
        logger.error("Make sure PostgreSQL is running and your .env is configured.")
