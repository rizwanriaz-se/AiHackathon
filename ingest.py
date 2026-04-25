import json
import shutil
from pathlib import Path
from typing import Any

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CHROMA_DIR = BASE_DIR / "chroma_db"


def _extract_customer(payload: Any) -> str | None:
    if isinstance(payload, dict):
        if payload.get("customer"):
            return str(payload["customer"])
        if payload.get("name"):
            return str(payload["name"])
    return None


def load_documents() -> list[Document]:
    documents: list[Document] = []

    if not DATA_DIR.exists():
        return documents

    for file_path in sorted(DATA_DIR.iterdir()):
        if not file_path.is_file():
            continue

        if file_path.suffix.lower() == ".json":
            with file_path.open("r", encoding="utf-8") as f:
                payload = json.load(f)

            if isinstance(payload, list):
                for item in payload:
                    customer = _extract_customer(item)
                    metadata = {"source": file_path.name}
                    if customer:
                        metadata["customer"] = customer
                    documents.append(
                        Document(
                            page_content=json.dumps(item, ensure_ascii=False),
                            metadata=metadata,
                        )
                    )
            else:
                customer = _extract_customer(payload)
                metadata = {"source": file_path.name}
                if customer:
                    metadata["customer"] = customer
                documents.append(
                    Document(
                        page_content=json.dumps(payload, ensure_ascii=False),
                        metadata=metadata,
                    )
                )

        elif file_path.suffix.lower() == ".txt":
            text = file_path.read_text(encoding="utf-8")
            documents.append(Document(page_content=text, metadata={"source": file_path.name}))

    return documents


def rebuild_vectorstore() -> int:
    raw_documents = load_documents()

    if CHROMA_DIR.exists():
        shutil.rmtree(CHROMA_DIR)

    splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
    chunks = splitter.split_documents(raw_documents)

    if chunks:
        embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
        vectorstore = Chroma.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=str(CHROMA_DIR),
        )
        # vectorstore.persist()
    else:
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)

    return len(chunks)


if __name__ == "__main__":
    total_chunks = rebuild_vectorstore()
    print(f"Ingestion complete. {total_chunks} chunks stored.")
