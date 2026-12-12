"""One-shot private operator forms. No operator credentials in viewer configuration."""
import streamlit as st


def command(client, action, label, body=None, identifier=None):
    if client.synthetic or client.config.api_url != "http://127.0.0.1:8000":
        return
    with st.expander("Operator · " + label):
        form_id = action + str(identifier)
        with st.form(form_id, clear_on_submit=True):
            secret = st.text_input("Operator API key", type="password", max_chars=256, key="key_" + form_id)
            confirmed = st.checkbox("I authorize this operation", key="confirm_" + form_id)
            if st.form_submit_button(label):
                if not confirmed:
                    st.warning("Explicit confirmation required.")
                    return
                with st.status("Running " + label) as status:
                    result = client.command(secret, action, body, identifier)
                    status.update(label="Completed", state="complete")
                if action == "groq":
                    st.warning("Model output is untrusted advice. Retrieved references may describe historical incidents.")
                st.json(result)
                st.caption("Reload the workspace to see updated history.")
