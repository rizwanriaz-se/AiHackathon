import csv
import io
import json
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
import streamlit as st

from export_utils import build_customer_summary_text, generate_summary_pdf_bytes


API_URL = "http://localhost:8000/chat"
CUSTOMERS_URL = "http://localhost:8000/customers"
CUSTOMER_PROFILE_URL = "http://localhost:8000/customer_profile"
ANALYTICS_LOG_PATH = Path(__file__).resolve().parent / "analytics_log.csv"  # ANALYTICS
HUMAN_MINUTES_PER_QUERY = 5.0  # ANALYTICS
AGENT_COST_PER_MINUTE = 0.50  # ANALYTICS

# MODIFIED: banking-focused examples required by problem statement
EXAMPLE_QUESTIONS = {
    "Who is John Doe?": "Who is John Doe?",
    "High-value + open complaints": "List all high-value customers (balance >5M PKR) with open complaints",
    "3+ missed payments": "Show me customers with 3+ missed payments",
    "Cross-sell for Sarah": "What cross-sell opportunities exist for Sarah?",
}


def _ensure_analytics_csv() -> None:
    # ANALYTICS: Create analytics CSV with headers if it doesn't exist.
    if ANALYTICS_LOG_PATH.exists():
        return

    with ANALYTICS_LOG_PATH.open("w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(
            csvfile,
            fieldnames=[
                "timestamp",
                "customer_id",
                "query",
                "response_time_seconds",
                "human_baseline_seconds",
                "time_saved_seconds",
                "upvote",
                "downvote",
                "satisfaction_after",
            ],
        )
        writer.writeheader()


def log_query_to_csv(
    timestamp: str,
    customer_id: str,
    query: str,
    response_time_seconds: float,
    human_baseline_seconds: float,
    time_saved_seconds: float,
    upvote: bool | None = None,
    downvote: bool | None = None,
    satisfaction_after: float | None = None,
) -> None:
    # ANALYTICS: Append one query interaction row to persistent CSV.
    _ensure_analytics_csv()
    with ANALYTICS_LOG_PATH.open("a", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(
            csvfile,
            fieldnames=[
                "timestamp",
                "customer_id",
                "query",
                "response_time_seconds",
                "human_baseline_seconds",
                "time_saved_seconds",
                "upvote",
                "downvote",
                "satisfaction_after",
            ],
        )
        writer.writerow(
            {
                "timestamp": timestamp,
                "customer_id": customer_id,
                "query": query,
                "response_time_seconds": f"{response_time_seconds:.3f}",
                "human_baseline_seconds": f"{human_baseline_seconds:.3f}",
                "time_saved_seconds": f"{time_saved_seconds:.3f}",
                "upvote": "None" if upvote is None else str(upvote),
                "downvote": "None" if downvote is None else str(downvote),
                "satisfaction_after": "" if satisfaction_after is None else f"{satisfaction_after:.2f}",
            }
        )


def _parse_bool_cell(value: str | None) -> bool | None:
    # ANALYTICS: Parse True/False/None stored as text in CSV.
    if value is None:
        return None
    text = str(value).strip().lower()
    if text == "true":
        return True
    if text == "false":
        return False
    return None


def recalculate_satisfaction_from_csv() -> tuple[float | None, int]:
    # ANALYTICS: Satisfaction proxy = upvotes / total feedbacks * 100.
    _ensure_analytics_csv()
    upvotes = 0
    feedback_count = 0
    with ANALYTICS_LOG_PATH.open("r", encoding="utf-8", newline="") as csvfile:
        reader = csv.DictReader(csvfile)
        for row in reader:
            upvote = _parse_bool_cell(row.get("upvote"))
            downvote = _parse_bool_cell(row.get("downvote"))
            if upvote is None and downvote is None:
                continue
            feedback_count += 1
            if upvote is True:
                upvotes += 1

    if feedback_count == 0:
        return None, 0
    return (upvotes / feedback_count) * 100.0, feedback_count


def update_feedback_in_csv(timestamp: str, is_upvote: bool) -> tuple[float | None, int]:
    # ANALYTICS: Update feedback fields for a query row and recalculate satisfaction.
    _ensure_analytics_csv()
    with ANALYTICS_LOG_PATH.open("r", encoding="utf-8", newline="") as csvfile:
        reader = csv.DictReader(csvfile)
        rows = list(reader)
        fieldnames = reader.fieldnames or []

    if not fieldnames:
        fieldnames = [
            "timestamp",
            "customer_id",
            "query",
            "response_time_seconds",
            "human_baseline_seconds",
            "time_saved_seconds",
            "upvote",
            "downvote",
            "satisfaction_after",
        ]

    for row in rows:
        if row.get("timestamp") == timestamp:
            row["upvote"] = "True" if is_upvote else "False"
            row["downvote"] = "False" if is_upvote else "True"
            break

    with ANALYTICS_LOG_PATH.open("w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    satisfaction, feedback_count = recalculate_satisfaction_from_csv()

    # Update satisfaction_after for the same row.
    with ANALYTICS_LOG_PATH.open("r", encoding="utf-8", newline="") as csvfile:
        reader = csv.DictReader(csvfile)
        rows = list(reader)
        fieldnames = reader.fieldnames or fieldnames

    for row in rows:
        if row.get("timestamp") == timestamp:
            row["satisfaction_after"] = "" if satisfaction is None else f"{satisfaction:.2f}"
            break

    with ANALYTICS_LOG_PATH.open("w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return satisfaction, feedback_count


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
    if "satisfaction" not in st.session_state:
        satisfaction, feedback_count = recalculate_satisfaction_from_csv()  # ANALYTICS
        st.session_state.satisfaction = satisfaction
        st.session_state.total_feedbacks = feedback_count
    if "total_feedbacks" not in st.session_state:
        st.session_state.total_feedbacks = 0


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
    st.session_state.satisfaction = None  # ANALYTICS: reset session display only
    st.session_state.total_feedbacks = 0  # ANALYTICS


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

    query_timestamp = f"{datetime.utcnow().isoformat(timespec='milliseconds')}Z_{time.time_ns()}"  # ANALYTICS
    start_time = time.time()  # ANALYTICS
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
                        answer_placeholder.markdown(full_answer + "▌")
                    elif current_event == "end":
                        try:
                            final_payload = json.loads(event_data)
                        except json.JSONDecodeError:
                            final_payload = {}
                        break

            if typing_placeholder:
                typing_placeholder.empty()
            final_answer = str(final_payload.get("answer", full_answer or "I don't have that information."))
            answer_placeholder.markdown(final_answer)

            structured_data = final_payload.get("structured_data", [])
            sources = final_payload.get("sources", [])
            customer_profile = final_payload.get("customer_profile")
            next_best_actions = final_payload.get("next_best_actions", [])
            full_answer = final_answer
        except requests.RequestException as exc:
            full_answer = f"Backend error: {exc}"
            typing_placeholder.empty()
            answer_placeholder.markdown(full_answer)
        finally:
            st.session_state.is_streaming = False

    end_time = time.time()  # ANALYTICS
    ai_seconds = max(0.0, end_time - start_time)  # ANALYTICS
    human_seconds = HUMAN_MINUTES_PER_QUERY * 60.0  # ANALYTICS
    saved_seconds = max(0.0, human_seconds - ai_seconds)  # ANALYTICS
    saved_minutes_this_query = saved_seconds / 60.0  # ANALYTICS

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": full_answer,
            "sources": sources if isinstance(sources, list) else [],
            "structured_data": structured_data if isinstance(structured_data, list) else [],
            "analytics_timestamp": query_timestamp,  # ANALYTICS
        }
    )
    st.session_state.last_interaction_summary = str(full_answer)
    st.session_state.saved_minutes += saved_minutes_this_query  # ANALYTICS
    st.session_state.recent_minutes.append(saved_minutes_this_query)  # ANALYTICS

    if isinstance(customer_profile, dict):
        st.session_state.current_profile = customer_profile
    elif customer_id:
        st.session_state.current_profile = fetch_customer_profile(customer_id)

    if isinstance(next_best_actions, list):
        st.session_state.next_best_actions = [str(item) for item in next_best_actions if str(item).strip()]
    else:
        st.session_state.next_best_actions = []

    log_query_to_csv(  # ANALYTICS
        timestamp=query_timestamp,
        customer_id=customer_id,
        query=user_query,
        response_time_seconds=ai_seconds,
        human_baseline_seconds=human_seconds,
        time_saved_seconds=saved_seconds,
        upvote=None,
        downvote=None,
        satisfaction_after=st.session_state.satisfaction if isinstance(st.session_state.satisfaction, float) else None,
    )

    st.toast("Streaming response complete")


def render_profile_panel() -> None:
    st.subheader("Customer Profile Panel")
    profile = st.session_state.current_profile
    is_streaming = st.session_state.is_streaming

    if not profile:
        st.info("No customer identified yet. Ask about a customer by name or ID.")
        return

    st.write(f"**Customer:** {profile.get('name', '-')} ({profile.get('customer_id', '-')})")
    st.write(
        "**Compact Summary:** "
        f"{profile.get('account_type', '-')} | {profile.get('balance_tier', '-')} | "
        f"{profile.get('risk_rating', '-')} | Missed payments: {profile.get('missed_payments', '-')}"
    )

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
        left, right = st.columns(2)
        for label, value in detail_fields:
            target = left if detail_fields.index((label, value)) % 2 == 0 else right
            target.write(f"**{label}:** {value}")

        complaints = profile.get("complaint_history", [])
        holdings = profile.get("product_holdings", [])
        st.write("**Complaint History:** " + (", ".join(complaints) if complaints else "None"))
        st.write("**Product Holdings:** " + (", ".join(holdings) if holdings else "None"))

    st.markdown("### Next-Best-Actions")
    if st.session_state.next_best_actions:
        for action in st.session_state.next_best_actions[:3]:
            st.write(f"- {action}")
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
        st.metric("Time saved this session", f"{st.session_state.saved_minutes:.2f} minutes")
        cost_avoided = st.session_state.saved_minutes * AGENT_COST_PER_MINUTE  # ANALYTICS
        st.metric("Cost avoided", f"${cost_avoided:.2f}")
        if st.session_state.satisfaction is None:  # ANALYTICS
            st.metric("Customer satisfaction proxy", "Awaiting feedback")
        else:
            st.metric("Customer satisfaction proxy", f"{st.session_state.satisfaction:.2f}%")
        if st.session_state.total_feedbacks >= 5:  # ANALYTICS
            st.info("Feedback-driven insight: Next-best-actions updated")

        if st.button("Reset impact metrics", disabled=is_streaming):
            reset_metrics()
            st.rerun()

        if st.session_state.recent_minutes:
            st.markdown("#### Saved minutes over last 5 queries")
            st.bar_chart(list(st.session_state.recent_minutes))

    left_col, right_col = st.columns([2, 1], gap="large")
    st.markdown(
        """
        <style>
            /* Make the right column sticky */
            [data-testid="column"]:nth-child(2) {
                position: sticky !important;
                top: 1rem !important;
                align-self: start !important;
                height: auto !important;
                overflow-y: auto !important;
                max-height: 90vh !important;
            }

            /* Disable sticky on narrow screens where columns stack */
            @media (max-width: 900px) {
                [data-testid="column"]:nth-child(2) {
                    position: static !important;
                    top: auto !important;
                    max-height: none !important;
                    overflow-y: visible !important;
                }
            }
        </style>
        """,
        unsafe_allow_html=True,
    )

    with left_col:
        render_example_queries(is_streaming=is_streaming)

        for idx, message in enumerate(st.session_state.messages):
            if message["role"] == "user":
                with st.chat_message("user"):
                    st.markdown(message["content"])
            else:
                with st.chat_message("assistant"):
                    msg_col, vote_col = st.columns([0.93, 0.07], gap="small")
                    with msg_col:
                        st.markdown(message["content"])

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
                        if st.button("👍", key=f"up_{idx}", disabled=is_streaming, help="Helpful"):
                            timestamp = message.get("analytics_timestamp")
                            if isinstance(timestamp, str):
                                satisfaction, feedback_count = update_feedback_in_csv(timestamp, True)  # ANALYTICS
                                st.session_state.satisfaction = satisfaction
                                st.session_state.total_feedbacks = feedback_count
                                st.toast("Feedback captured: thumbs up")
                                st.rerun()
                            else:
                                st.warning("Feedback unavailable for this message.")
                        if st.button("👎", key=f"down_{idx}", disabled=is_streaming, help="Not helpful"):
                            timestamp = message.get("analytics_timestamp")
                            if isinstance(timestamp, str):
                                satisfaction, feedback_count = update_feedback_in_csv(timestamp, False)  # ANALYTICS
                                st.session_state.satisfaction = satisfaction
                                st.session_state.total_feedbacks = feedback_count
                                st.toast("Feedback captured: thumbs down")
                                st.rerun()
                            else:
                                st.warning("Feedback unavailable for this message.")

        if st.session_state.pending_question and not st.session_state.is_streaming:
            prompt = st.session_state.pending_question
            st.session_state.pending_question = None
            submit_query(st.session_state.selected_customer, prompt)
            st.rerun()

    with left_col:
        if st.session_state.is_streaming:
            st.caption("Agent is typing...")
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
