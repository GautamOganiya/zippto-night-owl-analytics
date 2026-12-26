"""Central configuration and business rules for Zippto Night Owl."""

from pathlib import Path
import json

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = PROJECT_ROOT / "1797833337810-zippto_night_owl_v1.1"
SQL_DIR = PROJECT_ROOT / "sql"
QUESTIONS_SQL_DIR = SQL_DIR / "questions"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DB_PATH = PROCESSED_DIR / "zippto_night_owl.duckdb"
OUTPUT_DIR = PROJECT_ROOT / "output"
REPORTS_DIR = PROJECT_ROOT / "reports"

LAUNCH_TS_IST = "2026-09-28 00:00:00"
PRE_LAUNCH_START_DATE = "2026-08-03"
NIGHT_START_HOUR = 0   # inclusive (00:00 IST)
NIGHT_END_HOUR = 4     # exclusive (04:00 IST)

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def load_cost_sheet() -> dict:
    """Load cost parameters directly from the untouched source cost_sheet.json."""
    cost_path = RAW_DATA_DIR / "cost_sheet.json"
    with cost_path.open("r", encoding="utf-8") as f:
        return json.load(f)
