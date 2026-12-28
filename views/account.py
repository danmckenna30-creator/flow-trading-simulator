import streamlit as st

from terminal import account, ui

S = st.session_state

if S.get("username"):
    ui.page("Account")
    ui.read(f"Signed in as {S['username']}. Your trade ideas, crowd calls, rule calls, trading account, lab ideas, running versions and practice scores are saved.")
    if S.get("remember_pass"):
        ui.source("This browser remembers you. Signing out stops that.")
    account.phone_alerts()
    ui.section("Sign out")
    if st.button("Sign out"):
        account.sign_out()
else:
    ui.page("Sign in")
    ui.read("You're looking round as a guest. Signing in saves your work and opens the practice pages.")
    account.form()
    ui.source("If your account already has something saved, such as a trading account, it replaces what you did as a guest.")
