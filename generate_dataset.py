import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path


# NEW: dataset generation utility for 200 mock banking customers
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CSV_PATH = DATA_DIR / "banking_customers.csv"
JSON_PATH = DATA_DIR / "banking_customers.json"


FIRST_NAMES = [
    "Ali",
    "Ahmed",
    "Ayesha",
    "Fatima",
    "Hamza",
    "Hassan",
    "Hina",
    "Imran",
    "John",
    "Mariam",
    "Omar",
    "Sadia",
    "Sarah",
    "Usman",
    "Zain",
]
LAST_NAMES = [
    "Ahmed",
    "Butt",
    "Doe",
    "Hussain",
    "Iqbal",
    "Khan",
    "Malik",
    "Raza",
    "Shah",
    "Sheikh",
    "Tariq",
]
RELATIONSHIP_MANAGERS = [
    "RM Aamir",
    "RM Bilal",
    "RM Hira",
    "RM Nadia",
    "RM Sana",
    "RM Umair",
]
PRODUCT_POOL = [
    "savings",
    "current account",
    "credit card",
    "home loan",
    "auto loan",
    "term deposit",
    "insurance",
    "wealth advisory",
]
COMPLAINT_POOL = [
    "mobile app downtime",
    "credit card charge dispute",
    "ATM cash withdrawal issue",
    "delayed inward remittance",
    "branch service delay",
    "unauthorized transaction alert",
    "loan processing delay",
]
ACCOUNT_TYPES = ["retail", "corporate"]
BALANCE_TIERS = ["<1M PKR", "1M-5M PKR", ">5M PKR"]
RISK_RATINGS = ["low", "medium", "high"]


def _random_name() -> str:
    return f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"


def _random_date_within(days: int = 120) -> str:
    delta = timedelta(days=random.randint(1, days))
    return str(date.today() - delta)


def _build_record(index: int) -> dict[str, object]:
    customer_id = f"CUST{index:04d}"
    account_type = random.choices(ACCOUNT_TYPES, weights=[75, 25], k=1)[0]
    balance_tier = random.choices(BALANCE_TIERS, weights=[45, 35, 20], k=1)[0]
    missed_payments = random.choices([0, 1, 2, 3, 4, 5], weights=[35, 20, 15, 12, 10, 8], k=1)[0]
    open_complaints_count = random.choices([0, 1, 2, 3], weights=[50, 30, 15, 5], k=1)[0]
    open_complaints = open_complaints_count > 0

    complaint_history_count = random.randint(0, 3)
    complaint_history = random.sample(COMPLAINT_POOL, k=complaint_history_count) if complaint_history_count else []

    products_count = random.randint(1, 4)
    product_holdings = random.sample(PRODUCT_POOL, k=products_count)

    return {
        "customer_id": customer_id,
        "name": _random_name(),
        "account_type": account_type,
        "balance_tier": balance_tier,
        "complaint_history": complaint_history,
        "product_holdings": product_holdings,
        "contact_log": _random_date_within(120),
        "risk_rating": random.choices(RISK_RATINGS, weights=[55, 30, 15], k=1)[0],
        "relationship_manager": random.choice(RELATIONSHIP_MANAGERS),
        "missed_payments": int(missed_payments),
        "open_complaints": open_complaints,
        "open_complaints_count": int(open_complaints_count),
    }


def generate_dataset(total_records: int = 200) -> list[dict[str, object]]:
    # NEW: deterministic generation for repeatable hackathon demos
    random.seed(42)
    records = [_build_record(i) for i in range(1, total_records + 1)]

    # Ensure specific demo-friendly rows exist.
    records[0].update(
        {
            "customer_id": "CUST0001",
            "name": "John Doe",
            "account_type": "retail",
            "balance_tier": ">5M PKR",
            "complaint_history": ["credit card charge dispute", "branch service delay"],
            "product_holdings": ["savings", "credit card", "term deposit"],
            "contact_log": str(date.today() - timedelta(days=4)),
            "risk_rating": "medium",
            "relationship_manager": "RM Nadia",
            "missed_payments": 1,
            "open_complaints": True,
            "open_complaints_count": 1,
        }
    )
    records[1].update(
        {
            "customer_id": "CUST0002",
            "name": "Sarah Khan",
            "account_type": "retail",
            "balance_tier": "1M-5M PKR",
            "complaint_history": ["loan processing delay"],
            "product_holdings": ["savings", "insurance"],
            "contact_log": str(date.today() - timedelta(days=7)),
            "risk_rating": "low",
            "relationship_manager": "RM Hira",
            "missed_payments": 0,
            "open_complaints": False,
            "open_complaints_count": 0,
        }
    )
    records[2].update(
        {
            "customer_id": "CUST0003",
            "name": "Ayesha Malik",
            "account_type": "corporate",
            "balance_tier": ">5M PKR",
            "complaint_history": ["delayed inward remittance"],
            "product_holdings": ["current account", "wealth advisory", "term deposit"],
            "contact_log": str(date.today() - timedelta(days=2)),
            "risk_rating": "high",
            "relationship_manager": "RM Sana",
            "missed_payments": 4,
            "open_complaints": True,
            "open_complaints_count": 2,
        }
    )

    return records


def write_outputs(records: list[dict[str, object]]) -> None:
    # NEW: emit both CSV and JSON (CSV is used by ingestion)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "customer_id",
        "name",
        "account_type",
        "balance_tier",
        "complaint_history",
        "product_holdings",
        "contact_log",
        "risk_rating",
        "relationship_manager",
        "missed_payments",
        "open_complaints",
        "open_complaints_count",
    ]

    with CSV_PATH.open("w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            row = dict(record)
            row["complaint_history"] = json.dumps(row["complaint_history"], ensure_ascii=False)
            row["product_holdings"] = json.dumps(row["product_holdings"], ensure_ascii=False)
            writer.writerow(row)

    with JSON_PATH.open("w", encoding="utf-8") as jsonfile:
        json.dump(records, jsonfile, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    dataset = generate_dataset(total_records=200)
    write_outputs(dataset)
    print(f"Generated {len(dataset)} records at {CSV_PATH}")
