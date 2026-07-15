import json
import streamlit as st

import auth
import database as db
import rag_engine
import config

st.set_page_config(page_title="Chat", page_icon="💬", layout="wide")
auth.require_login()

user = st.session_state["user"]

# ---------------------------------------------------------------------------
# Sidebar: conversation list + new chat + export
# ---------------------------------------------------------------------------
with st.sidebar:
    st.subheader("🗂️ Your Conversations")

    if st.button("➕ New Conversation", use_container_width=True):
        conv_id = db.create_conversation(user["id"], title="New Conversation")
        st.session_state["conversation_id"] = conv_id
        st.rerun()

    conversations = db.list_conversations(user["id"])
    if not conversations and "conversation_id" not in st.session_state:
        conv_id = db.create_conversation(user["id"], title="New Conversation")
        st.session_state["conversation_id"] = conv_id
        conversations = db.list_conversations(user["id"])

    for conv in conversations:
        label = f"💬 {conv['title']}  \n_{conv['created_at'][:16].replace('T', ' ')}_"
        if st.button(label, key=f"conv_{conv['id']}", use_container_width=True):
            st.session_state["conversation_id"] = conv["id"]
            st.rerun()

    st.divider()

    # Export chat history
    st.subheader("⬇️ Export Chat History")
    current_conv_id = st.session_state.get("conversation_id")
    if current_conv_id:
        msgs = db.get_messages(current_conv_id)
        if msgs:
            txt_lines = []
            for m in msgs:
                speaker = "You" if m["role"] == "user" else config.COMPANY_NAME + " Bot"
                txt_lines.append(f"[{m['created_at']}] {speaker}: {m['content']}")
            txt_export = "\n\n".join(txt_lines)
            json_export = json.dumps(msgs, indent=2)

            st.download_button(
                "Download as .txt", data=txt_export,
                file_name=f"chat_history_{current_conv_id[:8]}.txt",
                mime="text/plain", use_container_width=True,
            )
            st.download_button(
                "Download as .json", data=json_export,
                file_name=f"chat_history_{current_conv_id[:8]}.json",
                mime="application/json", use_container_width=True,
            )
        else:
            st.caption("No messages yet in this conversation.")

# ---------------------------------------------------------------------------
# Main chat area
# ---------------------------------------------------------------------------
st.title(f"💬 {config.COMPANY_NAME} Support Assistant")
st.caption("Ask me anything about our products, policies, or services.")

conversation_id = st.session_state.get("conversation_id")
if not conversation_id:
    conversation_id = db.create_conversation(user["id"], title="New Conversation")
    st.session_state["conversation_id"] = conversation_id

history = db.get_messages(conversation_id)

# Suggested questions (only show before the conversation has real content)
suggestions = rag_engine.get_suggested_questions(limit=5)
if len(history) == 0 and suggestions:
    st.markdown("**💡 Suggested questions to get started:**")
    cols = st.columns(min(len(suggestions), 3) or 1)
    clicked_suggestion = None
    for i, q in enumerate(suggestions):
        with cols[i % len(cols)]:
            if st.button(q, key=f"sugg_{i}", use_container_width=True):
                clicked_suggestion = q
else:
    clicked_suggestion = None

# Render chat history
for m in history:
    with st.chat_message("user" if m["role"] == "user" else "assistant"):
        st.markdown(m["content"])
        if m["role"] == "assistant":
            existing_fb = db.get_feedback_for_message(m["id"], user["id"])
            col1, col2, col_src = st.columns([1, 1, 8])
            with col1:
                if st.button("👍", key=f"like_{m['id']}",
                             type=("primary" if existing_fb and existing_fb["rating"] == "like" else "secondary")):
                    db.set_feedback(m["id"], user["id"], "like")
                    st.rerun()
            with col2:
                if st.button("👎", key=f"dislike_{m['id']}",
                             type=("primary" if existing_fb and existing_fb["rating"] == "dislike" else "secondary")):
                    db.set_feedback(m["id"], user["id"], "dislike")
                    st.rerun()
            if m["sources"]:
                with st.expander("📚 Sources used"):
                    st.write(m["sources"])

# ---------------------------------------------------------------------------
# Chat input (typed or via suggested-question click)
# ---------------------------------------------------------------------------
user_query = st.chat_input("Type your question here…") or clicked_suggestion

if user_query:
    # 1. Save + show the user's message
    db.add_message(conversation_id, "user", user_query)
    with st.chat_message("user"):
        st.markdown(user_query)

    # 2. Retrieve relevant KB chunks (RAG retrieval step)
    hits = rag_engine.retrieve(user_query)
    source_titles = sorted({h["metadata"].get("title", "Untitled") for h in hits}) if hits else []

    # 3. Generate the answer, streaming tokens live
    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_answer = ""
        for token in rag_engine.generate_answer_stream(user_query, history, hits):
            full_answer += token
            placeholder.markdown(full_answer + "▌")
        placeholder.markdown(full_answer)

        if source_titles:
            with st.expander("📚 Sources used"):
                st.write(source_titles)

    # 4. Persist assistant message with its sources
    db.add_message(conversation_id, "assistant", full_answer,
                    sources=json.dumps(source_titles) if source_titles else None)

    # 5. Auto-title the conversation after the first exchange
    if len(history) == 0:
        title = (user_query[:40] + "…") if len(user_query) > 40 else user_query
        with db.get_conn() as conn:
            conn.execute("UPDATE conversations SET title=? WHERE id=?", (title, conversation_id))

    st.rerun()
