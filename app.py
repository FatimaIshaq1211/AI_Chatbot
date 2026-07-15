import streamlit as st
import database as db
import auth
import config

st.set_page_config(
    page_title=f"{config.COMPANY_NAME} Support Chatbot",
    page_icon="💬",
    layout="centered",
)

db.init_db()

# ---------------------------------------------------------------------------
# If already logged in -> show a small dashboard + logout button
# ---------------------------------------------------------------------------
if auth.is_logged_in():
    user = st.session_state["user"]
    st.title(f"👋 Welcome back, {user['username']}!")
    st.success(f"You are logged in as **{user['role']}**.")
    st.markdown(
        """
        Use the sidebar to navigate:
        - **💬 Chat** — talk to the AI support assistant
        - **❓ FAQ** — browse frequently asked questions
        - **🛠️ Admin Panel** — (admins only) manage the knowledge base
        """
    )
    if st.button("Log out"):
        auth.logout()
        st.rerun()
    st.stop()

# ---------------------------------------------------------------------------
# Login / Signup UI
# ---------------------------------------------------------------------------
st.title(f"💬 {config.COMPANY_NAME} AI Customer Support")
st.caption("Log in or create an account to start chatting with our AI assistant.")

tab_login, tab_signup = st.tabs(["🔑 Log In", "🆕 Sign Up"])

with tab_login:
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log In", use_container_width=True)

        if submitted:
            if auth.login(username, password):
                st.success("Login successful! Redirecting…")
                st.rerun()
            else:
                st.error("Invalid username or password.")

    with st.expander("ℹ️ Default admin credentials (for first-time setup)"):
        st.code(
            f"Username: {config.DEFAULT_ADMIN_USERNAME}\nPassword: {config.DEFAULT_ADMIN_PASSWORD}",
            language="text",
        )
        st.caption("Change this password in production by editing the users table or adding a change-password flow.")

with tab_signup:
    with st.form("signup_form"):
        new_username = st.text_input("Choose a username")
        new_email = st.text_input("Email")
        new_password = st.text_input("Choose a password", type="password")
        confirm_password = st.text_input("Confirm password", type="password")
        signup_submitted = st.form_submit_button("Create Account", use_container_width=True)

        if signup_submitted:
            if not new_username or not new_password:
                st.error("Username and password are required.")
            elif new_password != confirm_password:
                st.error("Passwords do not match.")
            else:
                ok, msg = db.create_user(new_username, new_email, new_password, role="user")
                if ok:
                    st.success(msg + " You can now log in from the Log In tab.")
                else:
                    st.error(msg)
