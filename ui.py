import csv
import io
import json
from collections import deque
from datetime import datetime
from typing import Any

import requests
import streamlit as st

from export_utils import build_customer_summary_text, generate_summary_pdf_bytes


API_URL = "http://localhost:8000/chat"
CUSTOMERS_URL = "http://localhost:8000/customers"
CUSTOMER_PROFILE_URL = "http://localhost:8000/customer_profile"

# MODIFIED: banking-focused examples required by problem statement
EXAMPLE_QUESTIONS = {
    "Who is John Doe?": "Who is John Doe?",
    "High-value + open complaints": "List all high-value customers (balance >5M PKR) with open complaints",
    "3+ missed payments": "Show me customers with 3+ missed payments",
    "Cross-sell for Sarah": "What cross-sell opportunities exist for Sarah?",
}


def init_state() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "saved_minutes" not in st.session_state:
        st.session_state.saved_minutes = 0
    if "recent_minutes" not in st.session_state:
        st.session_state.recent_minutes = deque(maxlen=5)
    if "pending_question" not in st.session_state:
        st.session_state.pending_question = None
    if "customer_options" not in st.session_state:
        st.session_state.customer_options = []
    if "selected_customer" not in st.session_state:
        st.session_state.selected_customer = ""
    if "current_profile" not in st.session_state:
        st.session_state.current_profile = None
    if "next_best_actions" not in st.session_state:
        st.session_state.next_best_actions = []
    if "last_interaction_summary" not in st.session_state:
        st.session_state.last_interaction_summary = ""
    if "export_text" not in st.session_state:
        st.session_state.export_text = ""
    if "is_streaming" not in st.session_state:
        st.session_state.is_streaming = False
    if "last_chip_selected" not in st.session_state:
        st.session_state.last_chip_selected = ""


def apply_styles() -> None:
    # UI_FIX: comprehensive CSS overhaul for chat, NBA visibility, profile panel, input bar, and responsiveness
    st.markdown(
        """
        <style>
            @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');
            
            .stApp {
                background: #f7f8fb;
                font-family: 'Inter', 'Roboto', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            }
            .block-container {
                max-width: 1280px;
                padding-top: 1.2rem;
                padding-bottom: 1rem;
            }
            .impact-card, .profile-card, .nba-card {
                border-radius: 14px;
                background: white;
                border: 1px solid #ececf3;
                padding: 12px 14px;
                margin-bottom: 10px;
                color: #111827 !important;
                line-height: 1.55;
            }
            .nba-card {
                max-height: none !important;
                overflow: visible !important;
                white-space: normal;
                word-wrap: break-word;
            }
            
            /* ISSUE 1 FIX: Highly specific selectors to prevent Streamlit themes from turning text white */
            .nba-list, .nba-list *, .nba-list p, .nba-list li, .nba-list div {
                color: #111827 !important;
                background-color: transparent !important;
                line-height: 1.6;
            }
            /* Smooth scrolling feel */
            html {
                scroll-behavior: smooth;
            }

            /* Slight card elevation */
            .profile-card, .impact-card {
                transition: all 0.2s ease;
            }
    
            .profile-card:hover {
                box-shadow: 0 4px 12px rgba(0,0,0,0.06);
            }
            .chat-bubble-user {
                background-color: #ffefef;
                border: 1px solid #ffd5d5;
                border-radius: 14px;
                padding: 12px 14px;
                color: #111827;
                word-break: break-word;
                font-size: 0.95rem;
                line-height: 1.55;
            }
            .chat-bubble-assistant {
                background-color: #ffffff;
                border: 1px solid #ececf3;
                border-radius: 14px;
                padding: 12px 14px;
                color: #111827;
                word-break: break-word;
                line-height: 1.55;
                font-size: 0.95rem; 
                box-shadow: 0 2px 8px rgba(17, 24, 39, 0.04);
            }
            .accent {
                color: #FF4B4B;
                font-weight: 600;
            }
            .label {
                color: #6b7280;
                font-size: 0.88rem;
            }
            .value {
                font-size: 1rem;
                margin-bottom: 8px;
                color: #111827 !important;
            }
            
            /* ISSUE 2 FIX: Chat input style improvements and button margins */
            /* Fix outer spacing */
            [data-testid="stChatInput"] {
                margin-top: 1rem !important;
                margin-bottom: 0.5rem !important;
            }

            /* Fix inner container */
            [data-testid="stChatInput"] > div {
                display: flex !important;
                align-items: center !important;
                border: 1px solid #e5e7eb;
                border-radius: 24px;
                padding: 0.4rem 0.8rem !important;
                background-color: #ffffff;
                box-shadow: 0 6px 16px rgba(17, 24, 39, 0.06);
            }

            /* Fix textarea width */
            [data-testid="stChatInput"] textarea {
                flex: 1;
                min-height: 48px !important;
                margin-right: 0.5rem;
            }
            /* Properly align the send button inside the input container */
            [data-testid="stChatInputSubmitButton"] {
                right: 0.6rem !important;
                bottom: 0.4rem !important;
            }
            [data-testid="stChatInputSubmitButton"] button {
                border-radius: 50% !important; 
                background-color: #FF4B4B !important; /* Make the button pop */
                color: white !important;
                transition: background-color 0.2s;
                padding
                font-size: 0.95rem;
                font-weight: 500;
                text-transform: uppercase;
                letter-spacing: 0.05em;
                border: none;
                cursor: pointer;
                box-shadow: 0 2px 6px rgba(255, 75, 75, 0.15);
            }
            [data-testid="stChatInputSubmitButton"] button:hover {
                background-color: #e63946 !important;
            }

            /* ISSUE 3 FIX: Global Button Hover States */
            div.stButton > button {
                transition: all 0.2s ease-in-out;
            }
            div.stButton > button:hover {
                border-color: #FF4B4B !important;
                color: white !important;
                background-color: #FF4B4B !important;
                transform: translateY(-1px);
                box-shadow: 0 4px 10px rgba(255, 75, 75, 0.25);
            }

            /* Compact thumbs feedback buttons */
            .thumb-buttons {
                display: inline-flex;
                gap: 0.35rem;
                align-items: center;
                justify-content: flex-end;
                width: 100%;
                margin-top: 0.2rem;
            }
            div[data-testid="column"] .thumb-buttons + div.stButton > button,
            div[data-testid="column"] div.stButton > button {
                border-radius: 10px;
            }
            div.stButton > button[kind="secondary"],
            div.stButton > button[kind="tertiary"] {
                font-size: 0.9rem;
                min-height: 1.8rem;
                padding: 0.1rem 0.35rem;
            }
            
            /* Typing Indicator Animations */
            .typing-indicator {
                color: #6b7280;
                font-size: 0.92rem;
                display: inline-flex;
                align-items: center;
                gap: 0.4rem;
            }
            .nba-list-item {
                color: #111827 !important;
                background: transparent !important;
                padding: 2px 0;
                font-size: 0.95rem;
            }
            .typing-dot {
                width: 6px;
                height: 6px;
                background: #9ca3af;
                border-radius: 50%;
                display: inline-block;
                animation: blink 1.2s infinite ease-in-out both;
            }
            .typing-dot:nth-child(2) { animation-delay: .15s; }
            .typing-dot:nth-child(3) { animation-delay: .3s; }
            @keyframes blink {
                0%, 80%, 100% { opacity: .25; transform: translateY(0); }
                40% { opacity: 1; transform: translateY(-1px); }
            }
            
            @media (max-width: 960px) {
                [data-testid="stHorizontalBlock"] {
                    flex-direction: column !important;
                }
                .block-container {
                    padding-left: 0.6rem;
                    padding-right: 0.6rem;
                }
            }
        </style>
        """,
        unsafe_allow_html=True,
    )

def _to_csv(rows: list[dict[str, Any]]) -> str:
    # NEW: CSV export helper for segment table results
    if not rows:
        return ""
    output = io.StringIO()
    fieldnames = list(rows[0].keys())
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def load_customer_options() -> list[dict[str, str]]:
    # NEW: get customer selector values from backend dataset
    try:
        response = requests.get(CUSTOMERS_URL, timeout=10)
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("customers", [])
        options = []
        for row in rows:
            cid = str(row.get("customer_id", "")).strip()
            name = str(row.get("name", "")).strip()
            if cid and name:
                options.append({"label": f"{name} ({cid})", "value": cid})
        return options
    except requests.RequestException:
        return [
            {"label": "John Doe (CUST0001)", "value": "CUST0001"},
            {"label": "Sarah Khan (CUST0002)", "value": "CUST0002"},
            {"label": "Ayesha Malik (CUST0003)", "value": "CUST0003"},
        ]


def reset_metrics() -> None:
    st.session_state.saved_minutes = 0
    st.session_state.recent_minutes = deque(maxlen=5)


def fetch_customer_profile(customer_id: str) -> dict[str, Any] | None:
    # NEW: explicit profile endpoint integration
    try:
        response = requests.post(CUSTOMER_PROFILE_URL, json={"customer_id": customer_id}, timeout=15)
        response.raise_for_status()
        payload = response.json()
        profile = payload.get("customer_profile")
        return profile if isinstance(profile, dict) else None
    except requests.RequestException:
        return None


def submit_query(customer_id: str, user_query: str) -> None:
    # MODIFIED: consume SSE stream from FastAPI /chat
    if st.session_state.is_streaming:
        return

    st.session_state.messages.append({"role": "user", "content": user_query})
    st.session_state.is_streaming = True
    st.toast("Streaming response started")

    full_answer = ""
    final_payload: dict[str, Any] = {}
    structured_data: list[dict[str, Any]] = []
    sources: list[str] = []
    customer_profile: dict[str, Any] | None = None
    next_best_actions: list[str] = []

    with st.chat_message("assistant"):
        answer_placeholder = st.empty()
        typing_placeholder = st.empty()
        typing_placeholder.info("Thinking...")

        try:
            with requests.post(
                API_URL,
                json={"customer_id": customer_id, "query": user_query},
                stream=True,
                headers={"Accept": "text/event-stream"},
                timeout=(10, 300),
            ) as response:
                response.raise_for_status()

                current_event = ""
                first_token_received = False

                for raw_line in response.iter_lines(decode_unicode=True):
                    if raw_line is None:
                        continue
                    line = raw_line.strip()
                    if not line:
                        continue

                    if line.startswith("event:"):
                        current_event = line.split(":", 1)[1].strip()
                        continue

                    if not line.startswith("data:"):
                        continue

                    event_data = line.split(":", 1)[1].lstrip()

                    if current_event == "token":
                        if not first_token_received:
                            typing_placeholder.empty()
                            first_token_received = True
                        full_answer += event_data
                        answer_placeholder.markdown(
                            f"<div class='chat-bubble-assistant'>{full_answer}▌</div>",
                            unsafe_allow_html=True,
                        )
                    elif current_event == "end":
                        try:
                            final_payload = json.loads(event_data)
                        except json.JSONDecodeError:
                            final_payload = {}
                        break

            if typing_placeholder:
                typing_placeholder.empty()
            final_answer = str(final_payload.get("answer", full_answer or "I don't have that information."))
            answer_placeholder.markdown(
                f"<div class='chat-bubble-assistant'>{final_answer}</div>",
                unsafe_allow_html=True,
            )

            structured_data = final_payload.get("structured_data", [])
            sources = final_payload.get("sources", [])
            customer_profile = final_payload.get("customer_profile")
            next_best_actions = final_payload.get("next_best_actions", [])
            full_answer = final_answer
        except requests.RequestException as exc:
            full_answer = f"Backend error: {exc}"
            typing_placeholder.empty()
            answer_placeholder.markdown(
                f"<div class='chat-bubble-assistant'>{full_answer}</div>",
                unsafe_allow_html=True,
            )
        finally:
            st.session_state.is_streaming = False

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": full_answer,
            "sources": sources if isinstance(sources, list) else [],
            "structured_data": structured_data if isinstance(structured_data, list) else [],
        }
    )
    st.session_state.last_interaction_summary = str(full_answer)
    st.session_state.saved_minutes += 3
    st.session_state.recent_minutes.append(3)

    if isinstance(customer_profile, dict):
        st.session_state.current_profile = customer_profile
    elif customer_id:
        st.session_state.current_profile = fetch_customer_profile(customer_id)

    if isinstance(next_best_actions, list):
        st.session_state.next_best_actions = [str(item) for item in next_best_actions if str(item).strip()]
    else:
        st.session_state.next_best_actions = []

    st.toast("Streaming response complete")


def render_profile_panel() -> None:
    # UI_FIX: collapsible profile panel with compact summary by default
    st.subheader("Customer Profile Panel")
    profile = st.session_state.current_profile
    is_streaming = st.session_state.is_streaming

    if not profile:
        st.info("No customer identified yet. Ask about a customer by name or ID.")
        return

    st.markdown(
        f"<div class='profile-card'><div class='label'>Customer</div><div class='value'>"
        f"{profile.get('name', '-')} ({profile.get('customer_id', '-')})</div></div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        f"<div class='profile-card'><div class='label'>Compact Summary</div><div class='value'>"
        f"{profile.get('account_type', '-')} | {profile.get('balance_tier', '-')} | "
        f"{profile.get('risk_rating', '-')} | Missed payments: {profile.get('missed_payments', '-')}</div></div>",
        unsafe_allow_html=True,
    )

    # UI_IMPROVEMENT: explicit full-profile expander
    with st.expander("Full Customer Profile", expanded=False):
        detail_fields = [
            ("Customer ID", profile.get("customer_id", "-")),
            ("Name", profile.get("name", "-")),
            ("Account Type", profile.get("account_type", "-")),
            ("Balance Tier", profile.get("balance_tier", "-")),
            ("Risk Rating", profile.get("risk_rating", "-")),
            ("Relationship Manager", profile.get("relationship_manager", "-")),
            ("Contact Log", profile.get("contact_log", "-")),
            ("Missed Payments (QTD)", profile.get("missed_payments", "-")),
            ("Open Complaints", profile.get("open_complaints", "-")),
            ("Open Complaints Count", profile.get("open_complaints_count", "-")),
        ]
        for label, value in detail_fields:
            st.markdown(
                f"<div class='profile-card'><div class='label'>{label}</div><div class='value'>{value}</div></div>",
                unsafe_allow_html=True,
            )

        complaints = profile.get("complaint_history", [])
        holdings = profile.get("product_holdings", [])
        st.markdown(
            f"<div class='profile-card'><div class='label'>Complaint History</div><div class='value'>"
            f"{', '.join(complaints) if complaints else 'None'}</div></div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            f"<div class='profile-card'><div class='label'>Product Holdings</div><div class='value'>"
            f"{', '.join(holdings) if holdings else 'None'}</div></div>",
            unsafe_allow_html=True,
        )

    # UI_FIX: ensure next-best-actions text remains visible
    st.markdown("<div class='nba-card'><span class='accent'>Next-Best-Actions</span></div>", unsafe_allow_html=True)
    if st.session_state.next_best_actions:
        st.markdown("<div class='nba-list'>", unsafe_allow_html=True)
        for action in st.session_state.next_best_actions[:3]:
            st.markdown(
                f"<div class='nba-list-item'>• {action}</div>",
                unsafe_allow_html=True
            )
        st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.write("- No action suggestions yet.")

    if st.button("Export Summary", use_container_width=True, disabled=is_streaming):
        st.session_state.export_text = build_customer_summary_text(
            customer_profile=profile,
            last_interaction_summary=st.session_state.last_interaction_summary,
            next_best_actions=st.session_state.next_best_actions,
        )

    if st.session_state.export_text:
        st.text_area("Copyable 360 Summary", st.session_state.export_text, height=220)
        st.download_button(
            "Download Summary (.txt)",
            data=st.session_state.export_text.encode("utf-8"),
            file_name=f"{profile.get('customer_id', 'customer')}_summary_{datetime.now().strftime('%Y%m%d')}.txt",
            mime="text/plain",
            use_container_width=True,
            disabled=is_streaming,
        )

        pdf_bytes = generate_summary_pdf_bytes(st.session_state.export_text)
        if pdf_bytes:
            st.download_button(
                "Download Summary (.pdf)",
                data=pdf_bytes,
                file_name=f"{profile.get('customer_id', 'customer')}_summary_{datetime.now().strftime('%Y%m%d')}.pdf",
                mime="application/pdf",
                use_container_width=True,
                disabled=is_streaming,
            )
        else:
            st.caption("Install `fpdf` to enable PDF export.")


def render_example_queries(is_streaming: bool) -> None:
    # NEW: chips (if available) with fallback to button rows
    chip_supported = hasattr(st, "chips")
    if chip_supported:
        selected_chip = None
        try:
            selected_chip = st.chips(
                "Example queries",
                list(EXAMPLE_QUESTIONS.keys()),
                selection_mode="single",
                key="example_chip_picker",
                disabled=is_streaming,
            )
        except Exception:
            selected_chip = None

        if selected_chip and selected_chip != st.session_state.last_chip_selected:
            st.session_state.pending_question = EXAMPLE_QUESTIONS[selected_chip]
            st.session_state.last_chip_selected = selected_chip
        elif not selected_chip:
            st.session_state.last_chip_selected = ""
    else:
        st.markdown("#### Example queries")
        c1, c2 = st.columns(2)
        if c1.button("Who is John Doe?", disabled=is_streaming):
            st.session_state.pending_question = EXAMPLE_QUESTIONS["Who is John Doe?"]
        if c2.button("High-value + open complaints", disabled=is_streaming):
            st.session_state.pending_question = EXAMPLE_QUESTIONS["High-value + open complaints"]
        c3, c4 = st.columns(2)
        if c3.button("3+ missed payments", disabled=is_streaming):
            st.session_state.pending_question = EXAMPLE_QUESTIONS["3+ missed payments"]
        if c4.button("Cross-sell for Sarah", disabled=is_streaming):
            st.session_state.pending_question = EXAMPLE_QUESTIONS["Cross-sell for Sarah"]


def main() -> None:
    st.set_page_config(page_title="Customer 360 AI Assistant", page_icon=":robot_face:", layout="wide")
    init_state()
    apply_styles()

    if not st.session_state.customer_options:
        # NEW: loading state while first customer list fetch happens
        with st.spinner("Loading customer list..."):
            st.session_state.customer_options = load_customer_options()
        if st.session_state.customer_options:
            st.session_state.selected_customer = st.session_state.customer_options[0]["value"]

    st.title("Customer 360 AI Assistant")

    is_streaming = st.session_state.is_streaming

    with st.sidebar:
        st.header("Controls")
        options = st.session_state.customer_options
        labels = [item["label"] for item in options]
        default_index = 0
        if st.session_state.selected_customer:
            for idx, item in enumerate(options):
                if item["value"] == st.session_state.selected_customer:
                    default_index = idx
                    break

        chosen_label = st.selectbox(
            "Select customer_id",
            labels,
            index=default_index if labels else 0,
            disabled=is_streaming,
        )
        selected_customer = next((item["value"] for item in options if item["label"] == chosen_label), "")
        st.session_state.selected_customer = selected_customer

        st.markdown("### Business Impact Panel")
        st.markdown(
            f"<div class='impact-card'><span class='accent'>Time saved this session:</span> "
            f"{st.session_state.saved_minutes} minutes</div>",
            unsafe_allow_html=True,
        )
        cost_avoided = st.session_state.saved_minutes * 0.50
        st.markdown(
            f"<div class='impact-card'><span class='accent'>Cost avoided:</span> "
            f"${cost_avoided:.2f}</div>",
            unsafe_allow_html=True,
        )
        st.markdown(
            "<div class='impact-card'><span class='accent'>Customer satisfaction proxy:</span> "
            "94%</div>",
            unsafe_allow_html=True,
        )

        if st.button("Reset impact metrics", disabled=is_streaming):
            reset_metrics()
            st.rerun()

        if st.session_state.recent_minutes:
            st.markdown("#### Saved minutes over last 5 queries")
            st.bar_chart(list(st.session_state.recent_minutes))

    # UI_IMPROVEMENT: responsive two-column layout (desktop 2:1, mobile stacked via CSS)
    left_col, right_col = st.columns([2, 1], gap="large")

    with left_col:
        render_example_queries(is_streaming=is_streaming)

        for idx, message in enumerate(st.session_state.messages):
            if message["role"] == "user":
                with st.chat_message("user"):
                    st.markdown(
                        f"<div class='chat-bubble-user'>{message['content']}</div>",
                        unsafe_allow_html=True,
                    )
            else:
                with st.chat_message("assistant"):
                    # UI_FIX: inline compact thumbs on the right side
                    msg_col, vote_col = st.columns([0.93, 0.07], gap="small")
                    with msg_col:
                        st.markdown(
                            f"<div class='chat-bubble-assistant'>{message['content']}</div>",
                            unsafe_allow_html=True,
                        )

                        structured_data = message.get("structured_data", [])
                        if isinstance(structured_data, list) and structured_data:
                            st.markdown("**Structured results**")
                            if isinstance(structured_data[0], dict):
                                st.dataframe(structured_data, use_container_width=True, hide_index=True)
                                csv_text = _to_csv(structured_data)
                                st.download_button(
                                    "Download as CSV",
                                    data=csv_text.encode("utf-8"),
                                    file_name=f"segment_results_{idx}.csv",
                                    mime="text/csv",
                                    key=f"segment_csv_{idx}",
                                    disabled=is_streaming,
                                )
                            else:
                                for item in structured_data:
                                    st.markdown(f"- {item}")

                        with st.expander("View sources"):
                            sources = message.get("sources", [])
                            if sources:
                                for source in sources:
                                    st.write(f"- {source}")
                            else:
                                st.write("No sources available.")

                    with vote_col:
                        st.markdown("<div class='thumb-buttons'>", unsafe_allow_html=True)
                        if st.button("👍", key=f"up_{idx}", disabled=is_streaming, help="Helpful"):
                            st.toast("Feedback captured: thumbs up")
                            print("Feedback: thumbs_up")
                        if st.button("👎", key=f"down_{idx}", disabled=is_streaming, help="Not helpful"):
                            st.toast("Feedback captured: thumbs down")
                            print("Feedback: thumbs_down")
                        st.markdown("</div>", unsafe_allow_html=True)

        if st.session_state.pending_question and not st.session_state.is_streaming:
            prompt = st.session_state.pending_question
            st.session_state.pending_question = None
            submit_query(st.session_state.selected_customer, prompt)
            st.rerun()

    # UI_FIX: chat input placement after message area for cleaner bottom alignment
    with left_col:
        if st.session_state.is_streaming:
            # UI_IMPROVEMENT: subtle typing indicator while stream is active
            st.markdown(
                """
                <div class="typing-indicator">
                    Agent is typing
                    <span class="typing-dot"></span>
                    <span class="typing-dot"></span>
                    <span class="typing-dot"></span>
                </div>
                """,
                unsafe_allow_html=True,
            )
        user_input = st.chat_input(
            "Ask a question about customers, segments, or opportunities...",
            disabled=is_streaming,
        )
    if user_input and not st.session_state.is_streaming:
        submit_query(st.session_state.selected_customer, user_input)
        st.rerun()

    with right_col:
        render_profile_panel()


if __name__ == "__main__":
    main()
