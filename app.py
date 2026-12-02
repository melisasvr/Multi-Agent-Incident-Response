"""
Streamlit UI for the multi-agent incident response pipeline.

Setup:
    pip install streamlit groq langgraph python-dotenv
Run (from the same folder as incident_response.py):
    streamlit run app.py
"""

import os
import re

import pandas as pd
import streamlit as st

import incident_response as ir

st.set_page_config(page_title="Incident Response", page_icon="🚨", layout="wide")

HERE = os.path.dirname(os.path.abspath(__file__))

LOG_RE = re.compile(
    r"\[(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})\]\s+"
    r"(ERROR|WARNING|WARN|INFO|DEBUG|CRITICAL|FATAL)",
    re.IGNORECASE,
)
LEVEL_MAP = {"WARNING": "WARN", "CRITICAL": "ERROR", "FATAL": "ERROR"}
LEVEL_COLORS = {"ERROR": "#e5484d", "WARN": "#f5a524", "INFO": "#3b82f6", "DEBUG": "#9ca3af"}

STEPS = [
    ("ANALYZE", "analysis", ir.analyze),
    ("HYPOTHESIZE", "hypotheses", ir.hypothesize),
    ("INVESTIGATE", "investigation", ir.investigate),
    ("REPORT", "report", ir.report),
]


def load_sample() -> str:
    path = os.path.join(HERE, "incident.txt")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return "Incident: High latency on checkout service\nLogs:\n[2026-12-02 09:14:22] ERROR timeout waiting for payment-gateway\n"


def parse_logs(text: str) -> pd.DataFrame:
    rows = []
    for m in LOG_RE.finditer(text):
        level = m.group(2).upper()
        rows.append({"ts": pd.to_datetime(m.group(1)), "level": LEVEL_MAP.get(level, level)})
    return pd.DataFrame(rows)


def show_log_overview(text: str) -> None:
    df = parse_logs(text)
    if df.empty:
        st.info("No timestamped log lines found for the chart. Expected lines like [2026-12-02 09:14:22] ERROR ...")
        return

    errors = int((df.level == "ERROR").sum())
    warns = int((df.level == "WARN").sum())
    span = df.ts.max() - df.ts.min()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Log lines", len(df))
    c2.metric("Errors", errors)
    c3.metric("Warnings", warns)
    total_s = int(span.total_seconds())
    c4.metric("Time span", f"{total_s // 60}m {total_s % 60:02d}s")

    df["minute"] = df.ts.dt.floor("min")
    counts = df.groupby(["minute", "level"]).size().unstack(fill_value=0)
    # Fill empty minutes so there are no gaps, and use text labels so edge bars don't get clipped
    full_range = pd.date_range(counts.index.min(), counts.index.max(), freq="min")
    counts = counts.reindex(full_range, fill_value=0)
    fmt = "%H:%M" if df.ts.dt.date.nunique() == 1 else "%m-%d %H:%M"
    counts.index = counts.index.strftime(fmt)
    order = [lvl for lvl in LEVEL_COLORS if lvl in counts.columns]
    counts = counts[order]
    st.caption("Log events per minute (built directly from your logs, no AI involved)")
    st.bar_chart(counts, color=[LEVEL_COLORS[lvl] for lvl in order])


# ---------------- Sidebar ----------------
with st.sidebar:
    st.header("Settings")
    api_key = st.text_input("Groq API key", type="password", help="Leave empty if it's set in your environment or .env")
    model = st.selectbox(
        "Model",
        ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
        help="120b is more careful, 20b is faster and cheaper.",
    )
    st.caption("Groq changes its model list now and then. Set GROQ_MODEL if you need a different one.")

if api_key:
    os.environ["GROQ_API_KEY"] = api_key
ir.MODEL = model

# ---------------- Main ----------------
st.title("🚨 Incident Response")
st.write("Paste an incident and its logs. Four agents will analyze it, form hypotheses, suggest checks, and write a postmortem.")

if "incident_text" not in st.session_state:
    st.session_state["incident_text"] = ""

col_a, col_b = st.columns([1, 1])
with col_a:
    if st.button("Load sample incident"):
        st.session_state["incident_text"] = load_sample()
with col_b:
    uploaded = st.file_uploader("Or upload a .txt / .log file", type=["txt", "log"], label_visibility="collapsed")
    if uploaded is not None:
        st.session_state["incident_text"] = uploaded.read().decode("utf-8", errors="replace")

incident = st.text_area(
    "Incident title, context and logs",
    key="incident_text",
    height=260,
    placeholder="Incident: High latency on checkout service\nLogs:\n[2026-12-02 09:14:22] ERROR timeout waiting for payment-gateway",
)

if incident.strip():
    show_log_overview(incident)

run = st.button("Run investigation", type="primary", disabled=not incident.strip())

if run:
    state = {"incident": incident.strip()}
    try:
        with st.status("Running agents...", expanded=True) as status:
            for name, _key, fn in STEPS:
                st.write(f"Step: {name}")
                state.update(fn(state))
            status.update(label="Investigation complete", state="complete", expanded=False)
        st.session_state["result"] = state
    except SystemExit as e:
        st.error(str(e))
    except Exception as e:
        st.error(f"Something went wrong: {e}")

result = st.session_state.get("result")
if result:
    tabs = st.tabs(["Report", "Analyze", "Hypotheses", "Investigate"])
    with tabs[0]:
        st.markdown(result["report"])
        full = "\n\n".join([result["analysis"], result["hypotheses"], result["investigation"], result["report"]])
        d1, d2 = st.columns(2)
        d1.download_button("Download report (.md)", result["report"], file_name="postmortem.md", mime="text/markdown")
        d2.download_button("Download full output (.md)", full, file_name="full_investigation.md", mime="text/markdown")
        st.caption("AI-written. Check it against your logs before you share it.")
    with tabs[1]:
        st.markdown(result["analysis"])
    with tabs[2]:
        st.markdown(result["hypotheses"])
    with tabs[3]:
        st.markdown(result["investigation"])