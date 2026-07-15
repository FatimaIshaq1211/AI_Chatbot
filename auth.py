"""
auth.py
-------
Thin helper layer around Streamlit's session_state for login/logout and
role-based access checks. Actual credential verification lives in database.py.
"""

import streamlit as st
import database as db


def is_logged_in():
    return st.session_state.get("user") is not None


def is_admin():
    user = st.session_state.get("user")
    return bool(user) and user.get("role") == "admin"


def login(username, password):
    user = db.verify_user(username, password)
    if user:
        st.session_state["user"] = user
        return True
    return False


def logout():
    for key in ["user", "conversation_id", "chat_messages"]:
        st.session_state.pop(key, None)


def require_login():
    """Call at the top of any protected page. Stops execution if not logged in."""
    if not is_logged_in():
        st.warning("🔒 Please log in from the main **App** page to continue.")
        st.stop()


def require_admin():
    require_login()
    if not is_admin():
        st.error("⛔ You do not have permission to view this page. Admins only.")
        st.stop()
