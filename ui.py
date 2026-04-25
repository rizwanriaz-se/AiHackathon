from collections import deque

import requests
import streamlit as st


API_URL = "http://localhost:8000/chat"
CUSTOMERS = ["Alice", "Bob", "Charlie"]
EXAMPLE_QUESTIONS = {
    "Alice": "What was Alice's last issue?",
    "Bob": "How can I expedite Bob's order?",
    "Charlie": "Summarize Charlie's tickets.",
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


def apply_styles() -> None:
    st.markdown(
        """
        <style>
            .stApp {
                background: #f7f8fb;
            }
            .block-container {
                max-width: 900px;
                padding-top: 1.5rem;
            }
            .impact-card {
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
            }
            .chat-bubble-assistant {
                background-color: #ffffff;
                border: 1px solid #ececf3;
                border-radius: 12px;
                padding: 10px 12px;
            }
            div.stButton > button {
                border-radius: 10px;
            }
            .accent {
                color: #FF4B4B;
                font-weight: 600;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def reset_metrics() -> None:
    st.session_state.saved_minutes = 0
    st.session_state.recent_minutes = deque(maxlen=5)


def submit_query(customer_id: str, user_query: str) -> None:
    st.session_state.messages.append({"role": "user", "content": user_query})

    with st.spinner("Thinking..."):
        try:
            response = requests.post(
                API_URL,
                json={"customer_id": customer_id, "query": user_query},
                timeout=60,
            )
            response.raise_for_status()
            payload = response.json()
            answer = payload.get("answer", "I don't have that information.")
            sources = payload.get("sources", [])
        except requests.RequestException as exc:
            answer = f"Backend error: {exc}"
            sources = []

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "sources": sources}
    )
    st.session_state.saved_minutes += 3
    st.session_state.recent_minutes.append(3)


def main() -> None:
    st.set_page_config(page_title="Customer 360 AI Assistant", page_icon=":robot_face:", layout="wide")
    init_state()
    apply_styles()

    st.title("Customer 360 AI Assistant")

    with st.sidebar:
        st.header("Controls")
        selected_customer = st.selectbox("Select customer_id", CUSTOMERS, index=0)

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

    st.markdown("#### Example questions")
    c1, c2, c3 = st.columns(3)
    if c1.button("Alice example"):
        st.session_state.pending_question = EXAMPLE_QUESTIONS["Alice"]
    if c2.button("Bob example"):
        st.session_state.pending_question = EXAMPLE_QUESTIONS["Bob"]
    if c3.button("Charlie example"):
        st.session_state.pending_question = EXAMPLE_QUESTIONS["Charlie"]

    for idx, message in enumerate(st.session_state.messages):
        if message["role"] == "user":
            with st.chat_message("user"):
                st.markdown(f"<div class='chat-bubble-user'>{message['content']}</div>", unsafe_allow_html=True)
        else:
            with st.chat_message("assistant"):
                st.markdown(
                    f"<div class='chat-bubble-assistant'>{message['content']}</div>",
                    unsafe_allow_html=True,
                )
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
        submit_query(selected_customer, prompt)
        st.rerun()

    user_input = st.chat_input("Ask a question about the selected customer...")
    if user_input:
        submit_query(selected_customer, user_input)
        st.rerun()


if __name__ == "__main__":
    main()
