import csv
import json
import shutil
from pathlib import Path
from typing import Any

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CHROMA_DIR = BASE_DIR / "chroma_db"
BANKING_CSV = DATA_DIR / "banking_customers.csv"  # NEW: primary banking dataset
BANKING_JSON = DATA_DIR / "banking_customers.json"  # NEW: optional alternate dataset


def _safe_json_list(value: str | list[str] | None) -> list[str]:
    # NEW: parse list-like columns from CSV/JSON safely
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    text = str(value).strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    except json.JSONDecodeError:
        pass
    return [part.strip() for part in text.split("|") if part.strip()]


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def _load_banking_records() -> list[dict[str, Any]]:
    # NEW: load 200-customer banking dataset (CSV preferred)
    records: list[dict[str, Any]] = []

    if BANKING_CSV.exists():
        with BANKING_CSV.open("r", encoding="utf-8", newline="") as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                records.append(
                    {
                        "customer_id": row.get("customer_id", "").strip(),
                        "name": row.get("name", "").strip(),
                        "account_type": row.get("account_type", "").strip(),
                        "balance_tier": row.get("balance_tier", "").strip(),
                        "complaint_history": _safe_json_list(row.get("complaint_history")),
                        "product_holdings": _safe_json_list(row.get("product_holdings")),
                        "contact_log": row.get("contact_log", "").strip(),
                        "risk_rating": row.get("risk_rating", "").strip(),
                        "relationship_manager": row.get("relationship_manager", "").strip(),
                        "missed_payments": int(row.get("missed_payments", "0") or 0),
                        "open_complaints": _as_bool(row.get("open_complaints", False)),
                        "open_complaints_count": int(row.get("open_complaints_count", "0") or 0),
                    }
                )
        return records

    if BANKING_JSON.exists():
        with BANKING_JSON.open("r", encoding="utf-8") as f:
            payload = json.load(f)
        if isinstance(payload, list):
            for row in payload:
                if not isinstance(row, dict):
                    continue
                records.append(
                    {
                        "customer_id": str(row.get("customer_id", "")).strip(),
                        "name": str(row.get("name", "")).strip(),
                        "account_type": str(row.get("account_type", "")).strip(),
                        "balance_tier": str(row.get("balance_tier", "")).strip(),
                        "complaint_history": _safe_json_list(row.get("complaint_history")),
                        "product_holdings": _safe_json_list(row.get("product_holdings")),
                        "contact_log": str(row.get("contact_log", "")).strip(),
                        "risk_rating": str(row.get("risk_rating", "")).strip(),
                        "relationship_manager": str(row.get("relationship_manager", "")).strip(),
                        "missed_payments": int(row.get("missed_payments", 0) or 0),
                        "open_complaints": _as_bool(row.get("open_complaints", False)),
                        "open_complaints_count": int(row.get("open_complaints_count", 0) or 0),
                    }
                )

    return records


def _load_legacy_documents() -> list[Document]:
    # MODIFIED: keep legacy fallback documents for resilience
    documents: list[Document] = []
    if not DATA_DIR.exists():
        return documents

    for file_path in sorted(DATA_DIR.iterdir()):
        if not file_path.is_file():
            continue
        if file_path.name in {"banking_customers.csv", "banking_customers.json"}:
            continue

        if file_path.suffix.lower() == ".json":
            with file_path.open("r", encoding="utf-8") as f:
                payload = json.load(f)

            if isinstance(payload, list):
                for item in payload:
                    if not isinstance(item, dict):
                        continue
                    customer = item.get("customer") or item.get("name")
                    metadata: dict[str, Any] = {"source": file_path.name}
                    if customer:
                        metadata["customer"] = str(customer)
                    documents.append(
                        Document(page_content=json.dumps(item, ensure_ascii=False), metadata=metadata)
                    )
            elif isinstance(payload, dict):
                customer = payload.get("customer") or payload.get("name")
                metadata = {"source": file_path.name}
                if customer:
                    metadata["customer"] = str(customer)
                documents.append(
                    Document(page_content=json.dumps(payload, ensure_ascii=False), metadata=metadata)
                )

        elif file_path.suffix.lower() == ".txt":
            text = file_path.read_text(encoding="utf-8")
            documents.append(Document(page_content=text, metadata={"source": file_path.name}))

    return documents


def load_documents() -> list[Document]:
    # MODIFIED: chunk each banking customer profile as a document with rich metadata
    records = _load_banking_records()
    documents: list[Document] = []

    if records:
        for record in records:
            complaints_text = ", ".join(record["complaint_history"]) or "None"
            products_text = ", ".join(record["product_holdings"]) or "None"
            profile_text = (
                f"Customer ID: {record['customer_id']}\n"
                f"Name: {record['name']}\n"
                f"Account Type: {record['account_type']}\n"
                f"Balance Tier: {record['balance_tier']}\n"
                f"Complaint History: {complaints_text}\n"
                f"Product Holdings: {products_text}\n"
                f"Contact Log: {record['contact_log']}\n"
                f"Risk Rating: {record['risk_rating']}\n"
                f"Relationship Manager: {record['relationship_manager']}\n"
                f"Missed Payments (QTD): {record['missed_payments']}\n"
                f"Open Complaints: {record['open_complaints']}\n"
                f"Open Complaints Count: {record['open_complaints_count']}"
            )
            metadata = {
                "source": BANKING_CSV.name if BANKING_CSV.exists() else BANKING_JSON.name,
                "customer_id": record["customer_id"],
                "customer": record["name"],
                "name": record["name"],
                "account_type": record["account_type"],
                "balance_tier": record["balance_tier"],
                "risk_rating": record["risk_rating"],
                "relationship_manager": record["relationship_manager"],
                "missed_payments": record["missed_payments"],
                "open_complaints": str(record["open_complaints"]).lower(),
                "open_complaints_count": record["open_complaints_count"],
            }
            documents.append(Document(page_content=profile_text, metadata=metadata))
        return documents

    return _load_legacy_documents()


def rebuild_vectorstore() -> int:
    raw_documents = load_documents()

    if CHROMA_DIR.exists():
        shutil.rmtree(CHROMA_DIR)

    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    chunks = splitter.split_documents(raw_documents)

    if chunks:
        embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
        Chroma.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=str(CHROMA_DIR),
        )
    else:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)

    return len(chunks)


if __name__ == "__main__":
    total_chunks = rebuild_vectorstore()
    print(f"Ingestion complete. {total_chunks} chunks stored.")
