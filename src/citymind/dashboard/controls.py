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


def selection(container, label, options, name):
    """Persist compatible selections even when Streamlit removes a hidden widget."""
    prior = st.session_state.get(name)
    index = options.index(prior) if prior in options else 0
    choice = container.selectbox(label, options, index=index)
    st.session_state[name] = choice
    return choice


def observations(client, overview=False):
    from citymind.dashboard.scenario import FACTORS
    import pandas as pd

    left, middle, right = st.columns(3)
    pollutant = selection(left, "Pollutant", list(FACTORS) if client.synthetic else ["PM2.5"], "pollutant")
    rows = client.series(pollutant)
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows)
    frame["measured_at"] = pd.to_datetime(frame.measured_at, utc=True, format="ISO8601")
    station = selection(middle, "Station", ["All", *frame.station.unique()], "station_" + client.city)
    window = selection(right, "History", ["24 hours", "7 days", "30 days", "All available"], "history")
    if station != "All":
        frame = frame[frame.station == station]
    latest = frame.measured_at.max()
    end = latest
    if not overview:
        day = st.date_input("Through date (UTC)", latest.date(), min_value=frame.measured_at.min().date(),
                            max_value=latest.date())
        end = min(latest, pd.Timestamp(day, tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1))
    frame = frame[frame.measured_at <= end]
    if window != "All available":
        frame = frame[frame.measured_at > end - pd.Timedelta(window)]
    return frame.sort_values("measured_at", ascending=False, kind="stable")


def open_page(page):
    st.session_state.workspace_page = page
    st.rerun()
