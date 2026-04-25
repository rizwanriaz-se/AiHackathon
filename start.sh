#!/bin/bash
python ingest.py
uvicorn app.main:app --reload --port 8000 &
streamlit run ui.py
