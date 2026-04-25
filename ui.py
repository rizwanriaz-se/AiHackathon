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


def apply_styles() -> None:
    st.markdown(
        """
        <style>
            .stApp {
                background: #f7f8fb;
            }
            .block-container {
                max-width: 1280px;
                padding-top: 1.2rem;
            }
            .impact-card, .profile-card, .nba-card {
                border-radius: 14px;
                background: white;
                border: 1px solid #ececf3;
                padding: 12px 14px;
                margin-bottom: 10px;
            }
            .chat-bubble-user {
                background-color: #ffefef;
                border: 1px solid #ffd5d5;
                border-radius: 12px;
                padding: 10px 12px;
                color: #000000;
            }
            .chat-bubble-assistant {
                background-color: #ffffff;
                border: 1px solid #ececf3;
                border-radius: 12px;
                padding: 10px 12px;
                color: #000000;
            }
            div.stButton > button {
                border-radius: 10px;
            }
            .accent {
                color: #FF4B4B;
                font-weight: 600;
            }
            .label {
                color: #6e6e7f;
                font-size: 0.9rem;
            }
            .value {
                font-size: 1rem;
                margin-bottom: 8px;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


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
    st.session_state.messages.append({"role": "user", "content": user_query})

    with st.spinner("Thinking..."):
        try:
            response = requests.post(
                API_URL,
                json={"customer_id": customer_id, "query": user_query},
                timeout=75,
            )
            response.raise_for_status()
            payload = response.json()
            answer = payload.get("answer", "I don't have that information.")
            sources = payload.get("sources", [])
            structured_data = payload.get("structured_data", [])
            customer_profile = payload.get("customer_profile")
            next_best_actions = payload.get("next_best_actions", [])
        except requests.RequestException as exc:
            answer = f"Backend error: {exc}"
            sources = []
            structured_data = []
            customer_profile = None
            next_best_actions = []

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": answer,
            "sources": sources,
            "structured_data": structured_data,
        }
    )
    st.session_state.last_interaction_summary = str(answer)
    st.session_state.saved_minutes += 3
    st.session_state.recent_minutes.append(3)

    # NEW: profile + NBA state update
    if isinstance(customer_profile, dict):
        st.session_state.current_profile = customer_profile
    elif customer_id:
        st.session_state.current_profile = fetch_customer_profile(customer_id)

    if isinstance(next_best_actions, list):
        st.session_state.next_best_actions = [str(item) for item in next_best_actions if str(item).strip()]
    else:
        st.session_state.next_best_actions = []


def render_profile_panel() -> None:
    # NEW: right-side customer profile panel with export actions
    st.subheader("Customer Profile Panel")
    profile = st.session_state.current_profile

    if not profile:
        st.info("No customer identified yet. Ask about a customer by name or ID.")
        return

    def show_field(label: str, value: Any) -> None:
        st.markdown(
            f"<div class='profile-card'><div class='label'>{label}</div><div class='value'>{value}</div></div>",
            unsafe_allow_html=True,
        )

    show_field("Customer ID", profile.get("customer_id", "-"))
    show_field("Name", profile.get("name", "-"))
    show_field("Account Type", profile.get("account_type", "-"))
    show_field("Balance Tier", profile.get("balance_tier", "-"))
    show_field("Risk Rating", profile.get("risk_rating", "-"))
    show_field("Relationship Manager", profile.get("relationship_manager", "-"))
    show_field("Contact Log", profile.get("contact_log", "-"))
    show_field("Missed Payments (QTD)", profile.get("missed_payments", "-"))
    show_field("Open Complaints", profile.get("open_complaints", "-"))
    show_field("Open Complaints Count", profile.get("open_complaints_count", "-"))

    complaints = profile.get("complaint_history", [])
    holdings = profile.get("product_holdings", [])
    show_field("Complaint History", ", ".join(complaints) if complaints else "None")
    show_field("Product Holdings", ", ".join(holdings) if holdings else "None")

    st.markdown("<div class='nba-card'><span class='accent'>Next-Best-Actions</span></div>", unsafe_allow_html=True)
    if st.session_state.next_best_actions:
        for action in st.session_state.next_best_actions[:3]:
            st.markdown(f"- {action}")
    else:
        st.write("- No action suggestions yet.")

    if st.button("Export Summary", use_container_width=True):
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
        )

        pdf_bytes = generate_summary_pdf_bytes(st.session_state.export_text)
        if pdf_bytes:
            st.download_button(
                "Download Summary (.pdf)",
                data=pdf_bytes,
                file_name=f"{profile.get('customer_id', 'customer')}_summary_{datetime.now().strftime('%Y%m%d')}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        else:
            st.caption("Install `fpdf` to enable PDF export.")


def main() -> None:
    st.set_page_config(page_title="Customer 360 AI Assistant", page_icon=":robot_face:", layout="wide")
    init_state()
    apply_styles()

    if not st.session_state.customer_options:
        st.session_state.customer_options = load_customer_options()
        if st.session_state.customer_options:
            st.session_state.selected_customer = st.session_state.customer_options[0]["value"]

    st.title("Customer 360 AI Assistant")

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

        chosen_label = st.selectbox("Select customer_id", labels, index=default_index if labels else 0)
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

        if st.button("Reset impact metrics"):
            reset_metrics()
            st.rerun()

        if st.session_state.recent_minutes:
            st.markdown("#### Saved minutes over last 5 queries")
            st.bar_chart(list(st.session_state.recent_minutes))

    left_col, right_col = st.columns([1.9, 1.1], gap="large")

    with left_col:
        st.markdown("#### Example queries")
        c1, c2 = st.columns(2)
        if c1.button("Who is John Doe?"):
            st.session_state.pending_question = EXAMPLE_QUESTIONS["Who is John Doe?"]
        if c2.button("High-value + open complaints"):
            st.session_state.pending_question = EXAMPLE_QUESTIONS["High-value + open complaints"]
        c3, c4 = st.columns(2)
        if c3.button("3+ missed payments"):
            st.session_state.pending_question = EXAMPLE_QUESTIONS["3+ missed payments"]
        if c4.button("Cross-sell for Sarah"):
            st.session_state.pending_question = EXAMPLE_QUESTIONS["Cross-sell for Sarah"]

        for idx, message in enumerate(st.session_state.messages):
            if message["role"] == "user":
                with st.chat_message("user"):
                    st.markdown(
                        f"<div class='chat-bubble-user'>{message['content']}</div>",
                        unsafe_allow_html=True,
                    )
            else:
                with st.chat_message("assistant"):
                    st.markdown(
                        f"<div class='chat-bubble-assistant'>{message['content']}</div>",
                        unsafe_allow_html=True,
                    )

                    structured_data = message.get("structured_data", [])
                    if isinstance(structured_data, list) and structured_data:
                        st.markdown("**Structured results**")
                        if structured_data and isinstance(structured_data[0], dict):
                            st.dataframe(structured_data, use_container_width=True, hide_index=True)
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

                    fb_col1, fb_col2 = st.columns(2)
                    if fb_col1.button("👍", key=f"up_{idx}"):
                        st.toast("Feedback captured: thumbs up")
                        print("Feedback: thumbs_up")
                    if fb_col2.button("👎", key=f"down_{idx}"):
                        st.toast("Feedback captured: thumbs down")
                        print("Feedback: thumbs_down")

        if st.session_state.pending_question:
            prompt = st.session_state.pending_question
            st.session_state.pending_question = None
            submit_query(st.session_state.selected_customer, prompt)
            st.rerun()

        user_input = st.chat_input("Ask a question about customers, segments, or opportunities...")
        if user_input:
            submit_query(st.session_state.selected_customer, user_input)
            st.rerun()

    with right_col:
        render_profile_panel()


if __name__ == "__main__":
    main()
