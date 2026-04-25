python ingest.py
start /B uvicorn app.main:app --reload --port 8000
streamlit run ui.py
