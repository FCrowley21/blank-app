
import streamlit as st

st.set_page_config(
    page_title="Running Performance Lab",
    page_icon="🏃",
    layout="wide"
)

st.title("Running Performance Lab")
st.caption("2027 Training & Racing Season")

page = st.sidebar.radio(
    "Navigation",
    [
        "Overview",
        "Training Planner",
        "Performance",
        "Race Calendar",
        "Personal Bests",
        "Calculators",
        "Recovery",
        "Shoe Tracker"
    ]
)

if page == "Overview":
    st.header("Performance Overview")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("Weekly Mileage Target", "55 km")
    col2.metric("Threshold Pace", "4:23/km")
    col3.metric("Historical 5K PB", "17:02")
    col4.metric("10K Goal", "Sub-40")

    st.subheader("Planned Weekly Mileage")

    st.bar_chart({
        "Planned km": [45, 48, 50, 55, 42, 55, 58, 60]
    })

    st.subheader("Upcoming Race Targets")

    st.table({
        "Race": ["6 km Road Race", "6 Mile Road Race"],
        "Date": ["21/02/2027", "03/05/2027"],
        "Target": ["22:00", "35:30"]
    })

else:
    st.header(page)
    st.info("This section is under development.")
