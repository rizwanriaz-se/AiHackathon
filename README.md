# AI-Powered Customer 360 Assistant

## Problem Statement
Support agents waste 35% of their time searching multiple systems for customer info.

## Solution Overview
This MVP combines RAG, Groq, and a Customer 360 workflow:
- **RAG pipeline** ingests customer tickets, profiles, and policy docs into ChromaDB.
- **Groq LLM (`llama-3.3-70b-versatile`)** generates grounded answers from retrieved context.
- **Customer 360 UI** lets agents chat by customer and see source transparency plus business impact.

## Setup Instructions
1. Clone the repo, create a virtual environment, and install dependencies:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Get a Groq API key from [console.groq.com](https://console.groq.com) and add it to `.env`:
   ```env
   GROQ_API_KEY=your_key_here
   ```
3. Run ingestion once:
   ```bash
   python ingest.py
   ```
4. Start the app:
   - Linux/Mac:
     ```bash
     ./start.sh
     ```
   - Windows:
     ```bat
     start.bat
     ```

## Hackathon Rubric Mapping
- **Business clarity:** includes measurable time saved metrics in-session.
- **AI innovation:** retrieval-augmented generation with live context retrieval.
- **UI/UX:** chat experience with answer sources for transparency.
- **Business impact:** sidebar panel shows minutes saved and estimated dollar savings.

## Demo Link
Add Loom demo link here.
