# MADSC301 — Business Intelligence Final Assignment
## Global Economic Indicators Monitor (World Bank ETL Pipeline)

**Course:** MADSC301 — Business Intelligence | EU Business School Munich  
**Student:** Rohit Kalotra  
**Term:** Term 3 — AY 2025/26

---

## Business Case

This pipeline tracks key macroeconomic indicators (GDP per capita, inflation, unemployment) across **G20 countries** from 2000–2023 using the **World Bank Open Data API** (free, no key required). It provides a daily-refreshed, analyst-ready PostgreSQL database that can be connected to any BI tool for trend monitoring and risk assessment.

**Questions this BI system answers:**
- Which countries are growing fastest in GDP per capita?
- How did the 2022 inflation surge differ across G20 economies?
- Is there a correlation between wealth (GDP) and unemployment?
- Where are the economic outliers / risk signals?

---

## Architecture

```
World Bank API (free)
        │
        ▼
  [ extract.py ]   ← HTTP requests with retry + backoff
        │
        ▼
  [ transform.py ] ← Pandas: null handling, dedup, outlier flagging, normalization
        │
        ├──────────────────────────────────→ /data/processed/*.csv
        │
        ▼
   [ load.py ]     ← psycopg2 upsert → PostgreSQL
        │
        ▼
  [ PostgreSQL ]
  ┌─────────────┐    ┌────────────┐    ┌───────────────┐
  │  countries  │────│ indicators │────│ economic_data │
  └─────────────┘    └────────────┘    └───────────────┘
        │
        ▼
 [ analysis.ipynb ] ← Pandas, Matplotlib, Seaborn
        │
        ▼
  Charts + Insights
```

**Orchestration:** `pipeline.py` uses **APScheduler** to run the full ETL daily at 06:00 UTC with optional email alerts on failure.

---

## Project Structure

```
world_bank_bi/
├── src/
│   ├── extract.py      # World Bank API client
│   ├── transform.py    # Pandas cleaning & normalization
│   ├── load.py         # PostgreSQL schema + upsert
│   └── pipeline.py     # APScheduler orchestrator
├── notebooks/
│   └── analysis.ipynb  # Full analysis & 5 visualizations
├── data/
│   └── processed/      # CSV snapshots saved after each run
├── .env.example        # Credential template
├── .gitignore          # Excludes .env and processed data
├── requirements.txt    # All dependencies
├── Dockerfile          # Container support
└── README.md
```

---

## Setup & Run

### 1. Clone and create virtual environment
```bash
git clone https://github.com/YOUR_USERNAME/world_bank_bi.git
cd world_bank_bi
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure credentials
```bash
cp .env.example .env
# Edit .env with your PostgreSQL credentials
```

### 3. Create the PostgreSQL database
```sql
CREATE DATABASE world_bank_bi;
```

### 4. Run the pipeline (one-shot)
```bash
python src/pipeline.py --run-once
```

### 5. Start the scheduler (daily at 06:00 UTC)
```bash
python src/pipeline.py
```

### 6. Open the analysis notebook
```bash
jupyter notebook notebooks/analysis.ipynb
```

---

## Docker (Bonus)
```bash
# Build image
docker build -t world_bank_bi .

# Run one-shot ETL
docker run --env-file .env world_bank_bi
```

---

## Database Schema

| Table | Description |
|---|---|
| `countries` | ISO country code + name (19 G20 countries) |
| `indicators` | Indicator code + full name (5 indicators) |
| `economic_data` | Fact table: value per country × indicator × year |

Key columns in `economic_data`:  
`value` (raw), `value_normalized` (0–1 min-max), `is_outlier` (IQR flag), `load_date`, `fetched_at`

---

## Data Source

**World Bank Open Data API** — `https://api.worldbank.org/v2/`  
Free, no authentication required. Data is licensed under CC BY 4.0.

**Indicators used:**
| Code | Description |
|---|---|
| NY.GDP.PCAP.CD | GDP per capita (current US$) |
| FP.CPI.TOTL.ZG | Inflation, consumer prices (annual %) |
| SL.UEM.TOTL.ZS | Unemployment, total (% of labor force) |
| NY.GDP.MKTP.CD | GDP total (current US$) |
| SP.POP.TOTL | Population, total |

---

## Key Findings

1. **China's GDP per capita grew ~10×** from 2000 to 2023 — the largest structural economic transformation in modern history.
2. **2022 inflation spike was universal** across G20 — post-COVID supply shocks + energy crisis averaged >8%.
3. **Argentina is a persistent outlier** — chronic inflation above 50%, unique structural risk.
4. **Negative GDP–unemployment correlation** holds broadly but breaks down for South Africa (structural unemployment at high GDP per capita).
5. **Brazil's lost decade** — GDP per capita in 2023 barely above its 2010 level.

---

## Dependencies

See `requirements.txt`. Key packages: `requests`, `pandas`, `numpy`, `psycopg2-binary`, `APScheduler`, `python-dotenv`, `matplotlib`, `seaborn`, `sqlalchemy`.
