import csv
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_chroma import Chroma
from langchain_groq import ChatGroq
from langchain_huggingface import HuggingFaceEmbeddings
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse


BASE_DIR = Path(__file__).resolve().parent.parent
CHROMA_DIR = BASE_DIR / "chroma_db"
DATA_DIR = BASE_DIR / "data"
BANKING_CSV = DATA_DIR / "banking_customers.csv"
BANKING_JSON = DATA_DIR / "banking_customers.json"

load_dotenv(BASE_DIR / ".env")

app = FastAPI(title="Customer 360 Assistant API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
vectorstore: Chroma | None = None

# NEW: in-memory customer index to support /customer_profile and query understanding
CUSTOMERS: list[dict[str, Any]] = []
CUSTOMER_BY_ID: dict[str, dict[str, Any]] = {}
CUSTOMER_BY_NAME: dict[str, dict[str, Any]] = {}


class ChatRequest(BaseModel):
    customer_id: str
    query: str


class CustomerProfileRequest(BaseModel):
    # NEW: request model for /customer_profile endpoint
    customer_id: str | None = None
    name: str | None = None


def _safe_json_list(value: str | list[str] | None) -> list[str]:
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


def load_customer_records() -> list[dict[str, Any]]:
    # NEW: load structured banking customer records from CSV/JSON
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


def refresh_customer_index() -> None:
    # NEW: keep local lookup maps synchronized with dataset
    global CUSTOMERS, CUSTOMER_BY_ID, CUSTOMER_BY_NAME
    CUSTOMERS = load_customer_records()
    CUSTOMER_BY_ID = {c["customer_id"].lower(): c for c in CUSTOMERS if c.get("customer_id")}
    CUSTOMER_BY_NAME = {c["name"].lower(): c for c in CUSTOMERS if c.get("name")}


def get_vectorstore() -> Chroma:
    global vectorstore
    if vectorstore is None:
        vectorstore = Chroma(
            persist_directory=str(CHROMA_DIR),
            embedding_function=embeddings,
        )
    return vectorstore


def ensure_vectorstore_data() -> None:
    # MODIFIED: keep existing startup ingestion behavior
    needs_ingest = not CHROMA_DIR.exists()

    if not needs_ingest:
        try:
            store = get_vectorstore()
            needs_ingest = store._collection.count() == 0
        except Exception:
            needs_ingest = True

    if needs_ingest:
        subprocess.run([sys.executable, "ingest.py"], cwd=BASE_DIR, check=True)
        global vectorstore
        vectorstore = None


def _find_customer(customer_id: str | None = None, name: str | None = None) -> dict[str, Any] | None:
    # NEW: lookup helper for id/name
    if customer_id:
        by_id = CUSTOMER_BY_ID.get(customer_id.strip().lower())
        if by_id:
            return by_id
    if name:
        by_name = CUSTOMER_BY_NAME.get(name.strip().lower())
        if by_name:
            return by_name
    return None


def _detect_specific_customer(query: str, selected_customer: str | None) -> dict[str, Any] | None:
    # NEW: infer specific customer from query by ID, full name, or selected value
    q = query.lower()
    id_match = re.search(r"\bcust\d{4}\b", q)
    if id_match:
        customer = _find_customer(customer_id=id_match.group(0).upper())
        if customer:
            return customer

    for name_key, customer in CUSTOMER_BY_NAME.items():
        if name_key in q:
            return customer

    if selected_customer:
        selected = selected_customer.strip()
        customer = _find_customer(customer_id=selected) or _find_customer(name=selected)
        if customer:
            return customer

    return None


def _is_segment_query(query: str) -> bool:
    # NEW: lightweight intent detection for segment-style requests
    q = query.lower()
    keywords = [
        "list all",
        "customers with",
        "high-value customers",
        "high value customers",
        "corporate accounts",
        "missed payments",
        "open complaints",
        "segment",
        "all corporate",
    ]
    return any(keyword in q for keyword in keywords)


def _match_segment_filters(query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # NEW: apply deterministic filters after RAG retrieval
    q = query.lower()
    filtered = list(candidates)

    if "corporate" in q:
        filtered = [c for c in filtered if c.get("account_type", "").lower() == "corporate"]
    if "retail" in q:
        filtered = [c for c in filtered if c.get("account_type", "").lower() == "retail"]

    if "high-value" in q or "high value" in q or ">5m" in q or "above pkr 5m" in q or "balance >5m" in q:
        filtered = [c for c in filtered if c.get("balance_tier", "") == ">5M PKR"]

    if "open complaints" in q:
        filtered = [c for c in filtered if bool(c.get("open_complaints"))]

    missed_match = re.search(r"(\d+)\s*\+\s*missed payments", q) or re.search(r"missed payments.*?(\d+)\+", q)
    if not missed_match and "missed payments" in q and "3+" in q:
        threshold = 3
    elif missed_match:
        threshold = int(missed_match.group(1))
    else:
        threshold = None
    if threshold is not None:
        filtered = [c for c in filtered if int(c.get("missed_payments", 0)) >= threshold]

    return filtered


def _structured_rows(customers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    # NEW: compact table rows for UI rendering
    rows: list[dict[str, Any]] = []
    for customer in customers:
        rows.append(
            {
                "customer_id": customer.get("customer_id"),
                "name": customer.get("name"),
                "account_type": customer.get("account_type"),
                "balance_tier": customer.get("balance_tier"),
                "missed_payments": customer.get("missed_payments"),
                "open_complaints_count": customer.get("open_complaints_count"),
                "risk_rating": customer.get("risk_rating"),
                "relationship_manager": customer.get("relationship_manager"),
            }
        )
    return rows


def _generate_next_best_actions(llm: ChatGroq, customer_profile: dict[str, Any]) -> list[str]:
    # NEW: dedicated prompt for next-best-actions
    profile_text = json.dumps(customer_profile, ensure_ascii=False)
    nba_prompt = (
        "Based on this customer banking profile, suggest 1-3 next-best-actions for a bank agent. "
        "Return each action on its own line without numbering.\n\n"
        f"Profile: {profile_text}\n\n"
        "Actions:"
    )
    raw = llm.invoke(nba_prompt).content
    actions = [line.strip("- ").strip() for line in str(raw).splitlines() if line.strip()]
    return actions[:3]


@app.on_event("startup")
def startup_event() -> None:
    ensure_vectorstore_data()
    refresh_customer_index()  # NEW


@app.get("/customers")
def get_customers() -> dict[str, object]:
    # NEW: helper endpoint for UI selector options
    return {
        "customers": [
            {"customer_id": c.get("customer_id"), "name": c.get("name")}
            for c in CUSTOMERS
        ]
    }


@app.post("/customer_profile")
def customer_profile(payload: CustomerProfileRequest) -> dict[str, object]:
    # NEW: returns full structured customer profile by customer_id or name
    profile = _find_customer(customer_id=payload.customer_id, name=payload.name)
    if not profile:
        raise HTTPException(status_code=404, detail="Customer not found")
    return {"customer_profile": profile}


@app.post("/chat")
async def chat(payload: ChatRequest) -> EventSourceResponse:
    print("payload:", payload)
    try:
        groq_api_key = os.getenv("GROQ_API_KEY")
        if not groq_api_key:
            print("GROQ_API_KEY is missing. Add it to .env and restart the API.")
            raise HTTPException(
                status_code=500,
                detail="GROQ_API_KEY is missing. Add it to .env and restart the API.",
            )

        store = get_vectorstore()
        specific_customer = _detect_specific_customer(payload.query, payload.customer_id)
        is_segment_query = _is_segment_query(payload.query)

        docs = []
        if specific_customer:
            docs = store.similarity_search(payload.query, k=5, filter={"customer_id": specific_customer["customer_id"]})
        if not docs:
            docs = store.similarity_search(payload.query, k=25 if is_segment_query else 5)

        sources: list[str] = []
        for doc in docs:
            source = doc.metadata.get("source")
            if isinstance(source, str) and source not in sources:
                sources.append(source)

        structured_data: list[dict[str, Any]] = []
        if is_segment_query:
            candidate_ids = []
            for doc in docs:
                cid = doc.metadata.get("customer_id")
                if isinstance(cid, str):
                    candidate_ids.append(cid.lower())
            candidate_profiles = [CUSTOMER_BY_ID[cid] for cid in candidate_ids if cid in CUSTOMER_BY_ID]
            if not candidate_profiles:
                candidate_profiles = CUSTOMERS

            matched = _match_segment_filters(payload.query, candidate_profiles)
            deduped: dict[str, dict[str, Any]] = {}
            for customer in matched:
                deduped[str(customer.get("customer_id"))] = customer
            structured_data = _structured_rows(list(deduped.values()))

        customer_profile_data = specific_customer if specific_customer else None
        next_best_actions: list[str] = []

        llm = ChatGroq(
            api_key=groq_api_key,
            model="llama-3.3-70b-versatile",
            temperature=0.0,
        )

        if customer_profile_data:
            next_best_actions = _generate_next_best_actions(llm, customer_profile_data)

        chunks = "\n\n".join(doc.page_content for doc in docs)
        prompt = (
            "You are a Customer 360 assistant for a bank. Use ONLY the following context to answer. "
            "If you don't know, say \"I don't have that information.\"\n\n"
            "Respond with:\n"
            "1) A concise plain-English summary\n"
            "2) If the query is about a customer segment, include a short list of matching customers.\n\n"
            f"Context:\n{chunks}\n\n"
            f"Question: {payload.query}\n"
            "Answer:"
        )

        async def event_generator():
            full_answer_chunks: list[str] = []
            async for chunk in llm.astream(prompt):
                token = getattr(chunk, "content", "")
                if token:
                    full_answer_chunks.append(str(token))
                    yield {"event": "token", "data": str(token)}

            final_data = json.dumps(
                {
                    "answer": "".join(full_answer_chunks),
                    "structured_data": structured_data,
                    "customer_profile": customer_profile_data,
                    "next_best_actions": next_best_actions,
                    "sources": sources,
                },
                ensure_ascii=False,
            )
            yield {"event": "end", "data": final_data}

        return EventSourceResponse(event_generator())
    except Exception as e:
        print("ERROR:", str(e))
        raise e