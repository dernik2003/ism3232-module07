"""Streamlit interface for the Spokewell Bike Repair capstone."""
# Author: Nikita Lemeshenko

import streamlit as st

from agent import SupportChatbot
from database import (
    all_parts,
    all_repairs,
    approve_request,
    create_tables,
    part_names,
    reject_request,
    repairs_by_status,
    set_part_stock,
    waiting_requests,
)
from fallback_model import FallbackModel
from keyword_model import KeywordModel
from settings import DB_FILE, INSTRUCTIONS, MODEL_NAME
from tools import SpokewellTools

COURSE_MODEL = "Course model with keyword fallback"
KEYWORDS_ONLY = "Keyword rules only"


def make_model(choice):
    """Use the same offline rules for keyword mode and for fallback."""
    keywords = KeywordModel()
    if choice == KEYWORDS_ONLY:
        return keywords
    try:
        from ollama_model import OllamaModel
    except ModuleNotFoundError as error:
        if error.name == "ollama":
            return keywords
        raise
    return FallbackModel(OllamaModel(MODEL_NAME), keywords)


st.set_page_config(page_title="Spokewell Bike Repair", page_icon="🚲")
create_tables(DB_FILE)
st.title("Spokewell Bike Repair")
choice = st.sidebar.radio("Model", [COURSE_MODEL, KEYWORDS_ONLY])
st.sidebar.caption(
    "Jamie uses keyword rules when Ollama is offline. These rules can look up "
    "repairs and parts. Filing or tracking a pickup change in chat requires the course model."
)

if "bot" not in st.session_state:
    st.session_state.bot = SupportChatbot(
        "Jamie", INSTRUCTIONS, SpokewellTools(DB_FILE), make_model(choice)
    )
    st.session_state.model_choice = choice
bot = st.session_state.bot
if choice != st.session_state.model_choice:
    bot.model = make_model(choice)
    st.session_state.model_choice = choice

chat_tab, staff_tab = st.tabs(["Chat", "Staff"])

with chat_tab:
    if not bot.history:
        st.caption("Try “Is repair R200 ready?” or “Do you have inner tube?”")
    for message in bot.history:
        if message["role"] in ("user", "assistant"):
            with st.chat_message(message["role"]):
                st.markdown(message["content"].replace("$", "\\$"))
    if "chat_notice" in st.session_state:
        st.info(st.session_state.pop("chat_notice"))

    question = st.chat_input("Ask Jamie about a repair, a part, or a pickup change")
    if question:
        previous_length = len(bot.history)
        with st.spinner("Jamie is checking…"):
            reply = bot.respond(question)
        # A payment handoff returns a reply without storing the customer's message.
        if len(bot.history) == previous_length:
            st.session_state.chat_notice = reply
        st.rerun()

with staff_tab:
    if "staff_notice" in st.session_state:
        st.info(st.session_state.pop("staff_notice"))

    st.subheader("Pickup changes awaiting approval")
    requests = waiting_requests(DB_FILE)
    if not requests:
        st.write("No pickup changes are waiting.")
    for request in requests:
        number = request["number"]
        details, approve, reject = st.columns([4, 1, 1])
        details.text(
            f"Request {number} · {request['ticket_id']} · Requested pickup {request['new_value']}"
        )
        if approve.button("Approve", key=f"approve_{number}"):
            st.session_state.staff_notice = approve_request(DB_FILE, number)
            st.rerun()
        if reject.button("Reject", key=f"reject_{number}"):
            st.session_state.staff_notice = reject_request(DB_FILE, number)
            st.rerun()

    st.subheader("Repair tickets")
    st.dataframe(all_repairs(DB_FILE), hide_index=True)
    st.subheader("Repairs by status")
    st.dataframe(repairs_by_status(DB_FILE), hide_index=True)

    st.subheader("Parts inventory")
    st.dataframe(all_parts(DB_FILE), hide_index=True)
    with st.form("update_stock", clear_on_submit=True):
        name = st.selectbox("Part", part_names(DB_FILE))
        stock = st.number_input("New quantity on hand", min_value=0, step=1, value=None)
        if st.form_submit_button("Save stock"):
            if stock is None:
                st.info("Enter the new quantity on hand.")
            else:
                set_part_stock(DB_FILE, name, stock)
                st.session_state.staff_notice = (
                    f"Stock saved for {name}: {stock} on hand."
                )
                st.rerun()
