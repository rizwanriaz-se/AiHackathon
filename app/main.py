import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from langchain_groq import ChatGroq
from pydantic import BaseModel


BASE_DIR = Path(__file__).resolve().parent.parent
CHROMA_DIR = BASE_DIR / "chroma_db"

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


class ChatRequest(BaseModel):
    customer_id: str
    query: str


def get_vectorstore() -> Chroma:
    global vectorstore
    if vectorstore is None:
        vectorstore = Chroma(
            persist_directory=str(CHROMA_DIR),
            embedding_function=embeddings,
        )
    return vectorstore


def ensure_vectorstore_data() -> None:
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


@app.on_event("startup")
def startup_event() -> None:
    ensure_vectorstore_data()


@app.post("/chat")
def chat(payload: ChatRequest) -> dict[str, object]:
    print("payload:", payload)
    try:
        groq_api_key = __import__("os").getenv("GROQ_API_KEY")
        if not groq_api_key:
            print("GROQ_API_KEY is missing. Add it to .env and restart the API.")
            raise HTTPException(
                status_code=500,
                detail="GROQ_API_KEY is missing. Add it to .env and restart the API.",
            )
        print("groq_api_key:", groq_api_key)
        store = get_vectorstore()

        customer_filter = {"customer": payload.customer_id}
        docs = store.similarity_search(payload.query, k=3, filter=customer_filter)
        if not docs:
            docs = store.similarity_search(payload.query, k=3)
        print("docs:", docs)
        chunks = "\n\n".join(doc.page_content for doc in docs)
        prompt = (
            "You are a Customer 360 assistant. Use ONLY the following context to answer. "
            "If you don't know, say \"I don't have that information.\"\n\n"
            f"Context:\n{chunks}\n\n"
            f"Question: {payload.query}\n"
            "Answer:"
        )
        print("prompt:", prompt)
        llm = ChatGroq(
            api_key=groq_api_key,
            model="llama-3.3-70b-versatile",
            temperature=0.0,
        )
        answer = llm.invoke(prompt).content

        sources: list[str] = []
        for doc in docs:
            source = doc.metadata.get("source")
            if isinstance(source, str) and source not in sources:
                sources.append(source)

        return {"answer": str(answer), "sources": sources}
    except Exception as e:
            print("ERROR:", str(e))
            raise e