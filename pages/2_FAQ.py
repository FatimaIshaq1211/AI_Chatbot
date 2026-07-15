import streamlit as st
import auth
import database as db
import config

st.set_page_config(page_title="FAQ", page_icon="❓", layout="wide")
auth.require_login()

st.title("❓ Frequently Asked Questions")
st.caption(f"Browse common questions about {config.COMPANY_NAME}. Can't find your answer? Ask our chatbot!")

entries = db.list_kb_entries()

if not entries:
    st.info("No FAQ entries yet. Please check back soon, or ask the chatbot directly.")
else:
    categories = sorted({e["category"] for e in entries})
    selected_category = st.selectbox("Filter by category", ["All"] + categories)

    search = st.text_input("🔍 Search FAQ", placeholder="e.g. refund, shipping, password reset…")

    filtered = entries
    if selected_category != "All":
        filtered = [e for e in filtered if e["category"] == selected_category]
    if search:
        s = search.lower()
        filtered = [e for e in filtered if s in e["title"].lower() or s in e["content"].lower()]

    st.markdown(f"**{len(filtered)} result(s)**")
    for e in filtered:
        with st.expander(f"**{e['title']}**  ·  _{e['category']}_"):
            st.write(e["content"])

    if st.button("💬 Didn't find your answer? Go to Chat"):
        st.switch_page("pages/1_💬_Chat.py")
