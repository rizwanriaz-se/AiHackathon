
```markdown
# AI-Powered Customer 360 Assistant – Full MVP for Hackathon (6h)

You are an expert Python developer. Build a complete, working customer 360 assistant using:

- **Groq** (free tier, model `llama-3.3-70b-versatile`) – for fast LLM inference  
- **LangChain** + **ChromaDB** – for RAG (retrieval augmented generation)  
- **FastAPI** – backend API  
- **Streamlit** – frontend UI  
- **No LiveKit** (stretch goal, but not needed for MVP)  

The assistant must answer questions about customers by retrieving relevant information from mock customer data (tickets, profiles, policies). It should demonstrate **business impact** with a real-time savings panel.

## Step 0 – Environment & Setup

The user will run these commands manually before starting Cursor:

```bash
# Create project folder
mkdir customer360_assistant && cd customer360_assistant

# Virtual environment
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows

# Install dependencies (add all to requirements.txt later)
pip install fastapi uvicorn streamlit langchain chromadb langchain-groq sentence-transformers python-dotenv
```

**Cursor's job**: Create a `requirements.txt` file with all needed packages.

## Step 1 – Folder Structure & Sample Data

Create the following structure:

```
customer360_assistant/
├── app/
│   └── main.py
├── data/
│   ├── alice_tickets.json
│   ├── bob_profile.json
│   ├── charlie_tickets.json
│   └── product_policy.txt
├── chroma_db/          (empty folder, will be populated)
├── ingest.py
├── ui.py
├── start.sh (or start.bat for Windows)
├── .env
└── README.md
```

**Sample data content** (create these files exactly):

**data/alice_tickets.json**:
```json
[
  {"id": "T100", "date": "2025-04-01", "issue": "Payment failed", "resolution": "Refund issued", "customer": "Alice"},
  {"id": "T101", "date": "2025-04-10", "issue": "Login not working", "resolution": "Password reset", "customer": "Alice"}
]
```

**data/bob_profile.json**:
```json
{
  "name": "Bob",
  "plan": "premium",
  "last_call": "2025-04-10",
  "complaint": "slow delivery",
  "lifetime_value": 1200
}
```

**data/charlie_tickets.json**:
```json
[
  {"id": "T200", "issue": "Wrong item shipped", "resolution": "Replacement sent", "customer": "Charlie"}
]
```

**data/product_policy.txt**:
```
Refund policy: Refunds take 3-5 business days. Premium users get expedited shipping within 24 hours. For wrong items, we send a replacement immediately.
```

## Step 2 – Ingestion Script (ingest.py)

Write `ingest.py` that:

1. Loads all JSON and TXT files from `data/`.
2. Splits text into chunks (chunk_size=500, overlap=50). Use `RecursiveCharacterTextSplitter` from LangChain.
3. Creates embeddings using `sentence-transformers/all-MiniLM-L6-v2` (via HuggingFaceEmbeddings).
4. Stores chunks in ChromaDB (persistent directory `chroma_db/`). Include metadata: source filename, customer name if applicable.
5. Prints "Ingestion complete. X chunks stored."

Make it idempotent (overwrites existing DB each run).

## Step 3 – FastAPI Backend (app/main.py)

Create `app/main.py` with:

- Environment: load `GROQ_API_KEY` from `.env` (user must get key from https://console.groq.com – it's free, no credit card).
- Initialize ChromaDB client pointing to `chroma_db/`.
- Define endpoint `POST /chat`:
  - Request body: `{"customer_id": str, "query": str}`
  - Retrieve top‑3 relevant chunks from ChromaDB. **Filter by metadata** where `customer` equals `customer_id` (if available in DB), else fallback to general retrieval.
  - Build prompt:
    ```
    You are a Customer 360 assistant. Use ONLY the following context to answer. If you don't know, say "I don't have that information."

    Context:
    {chunks}

    Question: {query}
    Answer:
    ```
  - Use `ChatGroq` from `langchain_groq` with model `"llama-3.3-70b-versatile"`, temperature 0.0.
  - Return JSON: `{"answer": str, "sources": list[str]}` (sources = source filenames from metadata).
- Add CORS middleware to allow Streamlit frontend.
- Run on `localhost:8000`.

## Step 4 – Streamlit UI (ui.py)

Create `ui.py` with:

- Title: **Customer 360 AI Assistant**.
- Sidebar:
  - Dropdown to select `customer_id` (Alice, Bob, Charlie).
  - **Business Impact Panel** (simulated metrics):
    - Time saved this session: start at 0, increment by 3 minutes per user question (mock).
    - Cost avoided: $0.50 per saved minute → display `$X.XX`.
    - Customer satisfaction proxy: 94% (static).
    - Reset button to zero.
  - Optional: simple bar chart of "saved minutes over last 5 queries" (stored in session state).
- Main area:
  - Chat history (messages stored in `st.session_state`).
  - Input box for user query.
  - On submit: call `http://localhost:8000/chat` with `{"customer_id": selected_id, "query": user_input}`.
  - Display assistant answer in a chat bubble.
  - Below answer, an expander: **View sources** – show list of retrieved document names.
  - Thumbs up/down buttons to log feedback (simple alert or console log).
- Use `st.spinner` while waiting for API.
- Custom CSS: modern chat styling, rounded corners, accent color (#FF4B4B).

## Step 5 – Running Scripts (start.sh / start.bat)

Create a startup script:

- **start.sh** (Linux/Mac):
  ```bash
  #!/bin/bash
  python ingest.py
  uvicorn app.main:app --reload --port 8000 &
  streamlit run ui.py
  ```
- **start.bat** (Windows):
  ```batch
  python ingest.py
  start /B uvicorn app.main:app --reload --port 8000
  streamlit run ui.py
  ```

## Step 6 – README.md

Create a `README.md` that includes:

- **Problem statement**: “Support agents waste 35% of their time searching multiple systems for customer info.”
- **Solution overview**: RAG + Groq + Customer 360 view.
- **Setup instructions**:
  1. Clone, create venv, install requirements.
  2. Get Groq API key, put in `.env`.
  3. Run `python ingest.py` once.
  4. Run `./start.sh` or double-click start.bat.
- **How it maps to hackathon rubric**:
  - Business clarity: measurable outcome (time saved).
  - AI innovation: RAG with real-time retrieval.
  - UI/UX: source transparency, chat interface.
  - Business impact: side panel with $ saved.
- **Demo link**: (user will add Loom later).

## Step 7 – Polish for Demo

- Add error handling: if Groq key missing, show friendly error.
- If ChromaDB empty, automatically call `ingest.py` on FastAPI startup.
- In Streamlit, provide example questions for each customer (show as clickable buttons):
  - Alice: “What was Alice’s last issue?”
  - Bob: “How can I expedite Bob’s order?”
  - Charlie: “Summarize Charlie’s tickets.”

## Step 8 – Final Instructions to the User

After Cursor generates all files, the user should:

1. Run `python ingest.py` to build the vector store.
2. Run `./start.sh` (or `start.bat`).
3. Open browser to `http://localhost:8501`.
4. Record a 2-minute demo showing:
   - Select customer → ask question → AI answers with sources.
   - Business impact panel increments.
5. Push to GitHub, submit.

## Testing Checklist

- [ ] `ingest.py` runs without errors and creates `chroma_db/`.
- [ ] FastAPI starts and `/chat` returns valid JSON.
- [ ] Streamlit loads, sends query, displays answer + sources.
- [ ] The answer is relevant to the customer (e.g., Alice’s payment issue).
- [ ] Sidebar metrics update on each query.

```