"""
extract.py — World Bank API Data Extractor
Fetches GDP per capita, inflation, and unemployment for G20 countries.
World Bank API: https://api.worldbank.org/v2/ (free, no key required)
"""

import requests
import logging
import time
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# World Bank API base URL
WB_BASE = "https://api.worldbank.org/v2"

# G20 country ISO codes
G20_COUNTRIES = [
    "US", "CN", "JP", "DE", "GB", "FR", "IN", "IT", "BR", "CA",
    "KR", "AU", "MX", "ID", "TR", "SA", "AR", "ZA", "RU"
]

# Indicators to fetch
INDICATORS = {
    "NY.GDP.PCAP.CD": "GDP per capita (current US$)",
    "FP.CPI.TOTL.ZG": "Inflation (annual %)",
    "SL.UEM.TOTL.ZS": "Unemployment rate (% of labor force)",
    "NY.GDP.MKTP.CD":  "GDP total (current US$)",
    "SP.POP.TOTL":     "Total population",
}

# Year range
START_YEAR = 2000
END_YEAR = 2023


def fetch_indicator(country_code: str, indicator_code: str, retries: int = 3) -> list[dict]:
    """
    Fetch a single indicator for a single country across all years.
    Returns a list of {country, country_code, indicator, year, value} dicts.
    """
    url = (
        f"{WB_BASE}/country/{country_code}/indicator/{indicator_code}"
        f"?format=json&per_page=100&mrv={END_YEAR - START_YEAR + 1}&date={START_YEAR}:{END_YEAR}"
    )

    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, timeout=15)
            response.raise_for_status()
            data = response.json()

            # World Bank API returns [metadata, data_array]
            if not isinstance(data, list) or len(data) < 2 or data[1] is None:
                logger.warning(f"No data for {country_code} / {indicator_code}")
                return []

            records = []
            for entry in data[1]:
                if entry.get("value") is not None:
                    records.append({
                        "country_name": entry["country"]["value"],
                        "country_code": entry["countryiso3code"] or country_code,
                        "indicator_code": indicator_code,
                        "indicator_name": INDICATORS[indicator_code],
                        "year": int(entry["date"]),
                        "value": float(entry["value"]),
                        "fetched_at": datetime.utcnow().isoformat(),
                    })
            return records

        except requests.exceptions.RequestException as e:
            logger.error(f"Attempt {attempt}/{retries} failed for {country_code}/{indicator_code}: {e}")
            if attempt < retries:
                time.sleep(2 ** attempt)  # exponential backoff

    return []


def extract_all() -> list[dict]:
    """
    Extract all indicators for all G20 countries.
    Returns a flat list of records.
    """
    all_records = []
    total = len(G20_COUNTRIES) * len(INDICATORS)
    done = 0

    logger.info(f"Starting extraction: {len(G20_COUNTRIES)} countries × {len(INDICATORS)} indicators")

    for country in G20_COUNTRIES:
        for indicator_code in INDICATORS:
            records = fetch_indicator(country, indicator_code)
            all_records.extend(records)
            done += 1
            logger.info(f"[{done}/{total}] {country} / {indicator_code} → {len(records)} rows")
            time.sleep(0.3)  # be polite to the API

    logger.info(f"Extraction complete. Total records fetched: {len(all_records)}")
    return all_records


if __name__ == "__main__":
    records = extract_all()
    print(f"\nSample record:\n{records[0] if records else 'No data'}")
    print(f"\nTotal records: {len(records)}")
