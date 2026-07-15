import os
import tempfile
import streamlit as st
import pandas as pd
import plotly.express as px

import auth
import database as db
import rag_engine
import config

st.set_page_config(page_title="Admin Panel", page_icon="🛠️", layout="wide")
auth.require_admin()

st.title("🛠️ Admin Panel")
st.caption("Manage the knowledge base, monitor usage, and review conversations.")

tab_kb, tab_docs, tab_logs, tab_stats = st.tabs(
    ["📚 Knowledge Base", "📄 Upload Documents", "🗂️ Conversation Logs", "📊 Usage & Performance"]
)

# ---------------------------------------------------------------------------
# TAB 1: Manual knowledge base entries (Add / Edit / Delete)
# ---------------------------------------------------------------------------
with tab_kb:
    st.subheader("Add a new knowledge base entry")
    with st.form("add_kb_form", clear_on_submit=True):
        title = st.text_input("Title / Question")
        category = st.text_input("Category", value="General")
        content = st.text_area("Content / Answer", height=150)
        submitted = st.form_submit_button("➕ Add Entry")
        if submitted:
            if not title or not content:
                st.error("Title and content are required.")
            else:
                entry_id = db.add_kb_entry(title, content, category, "manual", st.session_state["user"]["id"])
                n_chunks = rag_engine.upsert_kb_entry(entry_id, title, content, category)
                st.success(f"Added '{title}' and indexed into {n_chunks} chunk(s).")
                st.rerun()

    st.divider()
    st.subheader("Existing entries")
    entries = db.list_kb_entries()
    if not entries:
        st.info("No knowledge base entries yet. Add one above, or upload a document in the next tab.")
    for e in entries:
        with st.expander(f"{e['title']}  ·  _{e['category']}_  ·  ({e['source_type']})"):
            with st.form(f"edit_form_{e['id']}"):
                new_title = st.text_input("Title", value=e["title"], key=f"t_{e['id']}")
                new_category = st.text_input("Category", value=e["category"], key=f"c_{e['id']}")
                new_content = st.text_area("Content", value=e["content"], height=120, key=f"ct_{e['id']}")
                col1, col2 = st.columns(2)
                with col1:
                    save = st.form_submit_button("💾 Save Changes", use_container_width=True)
                with col2:
                    delete = st.form_submit_button("🗑️ Delete Entry", use_container_width=True)

                if save:
                    db.update_kb_entry(e["id"], new_title, new_content, new_category)
                    rag_engine.upsert_kb_entry(e["id"], new_title, new_content, new_category)
                    st.success("Entry updated and re-indexed.")
                    st.rerun()
                if delete:
                    db.delete_kb_entry(e["id"])
                    rag_engine.delete_by_prefix(f"entry-{e['id']}")
                    st.warning("Entry deleted.")
                    st.rerun()

# ---------------------------------------------------------------------------
# TAB 2: Upload PDFs / index a URL (bonus features)
# ---------------------------------------------------------------------------
with tab_docs:
    st.subheader("📄 Upload a PDF to extend the knowledge base")
    pdf_file = st.file_uploader("Choose a PDF file", type=["pdf"])
    if pdf_file is not None and st.button("Ingest PDF"):
        with st.spinner("Extracting text, chunking, and generating embeddings…"):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(pdf_file.read())
                tmp_path = tmp.name

            doc_id = db.add_kb_document(pdf_file.name, "pdf", pdf_file.name, 0,
                                         st.session_state["user"]["id"])
            n_chunks = rag_engine.index_pdf(tmp_path, pdf_file.name, doc_id)
            with db.get_conn() as conn:
                conn.execute("UPDATE kb_documents SET chunk_count=? WHERE id=?", (n_chunks, doc_id))
            os.unlink(tmp_path)
        st.success(f"Indexed '{pdf_file.name}' into {n_chunks} chunk(s).")
        st.rerun()

    st.divider()
    st.subheader("🌐 Index a website URL")
    url_input = st.text_input("Website URL", placeholder="https://example.com/faq")
    if url_input and st.button("Ingest URL"):
        with st.spinner("Fetching page, extracting text, and generating embeddings…"):
            try:
                doc_id = db.add_kb_document(url_input, "url", url_input, 0,
                                             st.session_state["user"]["id"])
                n_chunks = rag_engine.index_url(url_input, url_input, doc_id)
                with db.get_conn() as conn:
                    conn.execute("UPDATE kb_documents SET chunk_count=? WHERE id=?", (n_chunks, doc_id))
                st.success(f"Indexed {url_input} into {n_chunks} chunk(s).")
            except Exception as ex:
                st.error(f"Failed to ingest URL: {ex}")
        st.rerun()

    st.divider()
    st.subheader("Ingested documents")
    docs = db.list_kb_documents()
    if docs:
        st.dataframe(pd.DataFrame(docs)[["filename", "source_type", "chunk_count", "created_at"]],
                      use_container_width=True, hide_index=True)
    else:
        st.caption("No documents uploaded yet.")

# ---------------------------------------------------------------------------
# TAB 3: Conversation logs + feedback
# ---------------------------------------------------------------------------
with tab_logs:
    st.subheader("Conversation logs")
    with db.get_conn() as conn:
        rows = conn.execute("""
            SELECT c.id as conversation_id, u.username, c.title, c.created_at,
                   COUNT(m.id) as message_count
            FROM conversations c
            JOIN users u ON c.user_id = u.id
            LEFT JOIN messages m ON m.conversation_id = c.id
            GROUP BY c.id
            ORDER BY c.created_at DESC
        """).fetchall()
        conv_df = pd.DataFrame([dict(r) for r in rows])

    if conv_df.empty:
        st.info("No conversations yet.")
    else:
        st.dataframe(conv_df, use_container_width=True, hide_index=True)

        selected_conv = st.selectbox(
            "🔍 Inspect a conversation",
            options=conv_df["conversation_id"].tolist(),
            format_func=lambda cid: conv_df[conv_df.conversation_id == cid]["title"].values[0],
        )
        if selected_conv:
            msgs = db.get_messages(selected_conv)
            for m in msgs:
                speaker = "🧑 User" if m["role"] == "user" else "🤖 Bot"
                st.markdown(f"**{speaker}** _( {m['created_at'][:19]} )_")
                st.write(m["content"])
                if m["role"] == "assistant":
                    with db.get_conn() as conn:
                        fb = conn.execute(
                            "SELECT rating, COUNT(*) c FROM feedback WHERE message_id=? GROUP BY rating",
                            (m["id"],)
                        ).fetchall()
                    if fb:
                        st.caption(" · ".join(f"{r['rating']}: {r['c']}" for r in fb))
                st.divider()

# ---------------------------------------------------------------------------
# TAB 4: Usage & performance monitoring
# ---------------------------------------------------------------------------
with tab_stats:
    st.subheader("📊 Usage overview")
    stats = db.usage_stats()
    fb_stats = db.feedback_stats()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Users", stats["total_users"])
    c2.metric("Conversations", stats["total_conversations"])
    c3.metric("User Messages", stats["total_user_messages"])
    c4.metric("KB Entries", stats["total_kb_entries"])

    st.metric("Indexed vector chunks", rag_engine.kb_chunk_count())

    st.divider()
    st.subheader("👍 / 👎 Feedback breakdown")
    if fb_stats:
        fb_df = pd.DataFrame(list(fb_stats.items()), columns=["rating", "count"])
        fig = px.pie(fb_df, names="rating", values="count", title="User Feedback Distribution",
                      color="rating", color_discrete_map={"like": "#2ecc71", "dislike": "#e74c3c"})
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.caption("No feedback submitted yet.")

    st.divider()
    st.subheader("💬 Messages over time")
    with db.get_conn() as conn:
        rows = conn.execute("""
            SELECT DATE(created_at) as day, COUNT(*) as count
            FROM messages WHERE role='user'
            GROUP BY DATE(created_at) ORDER BY day
        """).fetchall()
    if rows:
        df = pd.DataFrame([dict(r) for r in rows])
        fig2 = px.bar(df, x="day", y="count", title="User messages per day")
        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.caption("No message activity yet.")
