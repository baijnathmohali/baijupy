"""
ICGM Chatbot — Streamlit frontend for the Trade Investigation System.

Features:
- Submit trade dispute emails for investigation
- Real-time status polling
- Human-in-the-Loop review panel
- Markdown investigation report viewer
- Case history sidebar
"""

from __future__ import annotations

import os
import time

import requests
import streamlit as st

BACKEND_URL = os.environ.get("BACKEND_URL", "http://localhost:8000")

st.set_page_config(
    page_title="Trade Investigation — ICGM",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown(
    """
<style>
.case-badge-running { background: #2196F3; color: white; padding: 2px 8px; border-radius: 12px; font-size: 12px; }
.case-badge-completed { background: #4CAF50; color: white; padding: 2px 8px; border-radius: 12px; font-size: 12px; }
.case-badge-awaiting { background: #FF9800; color: white; padding: 2px 8px; border-radius: 12px; font-size: 12px; }
.case-badge-failed { background: #F44336; color: white; padding: 2px 8px; border-radius: 12px; font-size: 12px; }
.report-container { border: 1px solid #ddd; border-radius: 8px; padding: 16px; background: #fafafa; }
</style>
""",
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------
if "cases" not in st.session_state:
    st.session_state.cases = {}  # case_id -> case_dict
if "active_case_id" not in st.session_state:
    st.session_state.active_case_id = None
if "polling" not in st.session_state:
    st.session_state.polling = False


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _badge_html(status: str) -> str:
    classes = {
        "running": "case-badge-running",
        "awaiting_review": "case-badge-awaiting",
        "completed": "case-badge-completed",
        "failed": "case-badge-failed",
    }
    cls = classes.get(status, "case-badge-running")
    return f'<span class="{cls}">{status.replace("_", " ").upper()}</span>'


def _fetch_case(case_id: str) -> dict | None:
    try:
        r = requests.get(f"{BACKEND_URL}/api/cases/{case_id}", timeout=5)
        if r.ok:
            return r.json()
    except requests.RequestException:
        pass
    return None


def _load_sample_email(path: str) -> str:
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    full_path = os.path.join(base, "data", "sample_emails", path)
    if os.path.exists(full_path):
        return open(full_path).read()
    return ""


# ---------------------------------------------------------------------------
# Sidebar — case history
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("🔍 ICGM")
    st.caption("Trade Investigation System")
    st.divider()

    if st.button("🔄 Refresh Cases", use_container_width=True):
        try:
            r = requests.get(f"{BACKEND_URL}/api/cases", timeout=5)
            if r.ok:
                data = r.json()
                for case in data.get("cases", []):
                    st.session_state.cases[case["case_id"]] = case
        except requests.RequestException:
            st.warning("Backend unreachable")

    st.subheader("Recent Cases")
    if st.session_state.cases:
        for cid, case in sorted(
            st.session_state.cases.items(),
            key=lambda x: x[1].get("created_at", ""),
            reverse=True,
        )[:10]:
            ref = case.get("case_reference") or cid[:8]
            status = case.get("status", "unknown")
            col1, col2 = st.columns([3, 1])
            with col1:
                if st.button(f"📁 {ref}", key=f"case_{cid}", use_container_width=True):
                    st.session_state.active_case_id = cid
            with col2:
                st.markdown(_badge_html(status), unsafe_allow_html=True)
    else:
        st.caption("No cases yet. Submit an email to start.")

    st.divider()
    st.caption(f"Backend: `{BACKEND_URL}`")

# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------

st.title("🏦 Trade Investigation — Middle Office")

tab_new, tab_case = st.tabs(["📧 New Investigation", "📋 Case Details"])

# ---- Tab 1: New Investigation ----
with tab_new:
    st.subheader("Submit Trade Dispute Email")

    col_samples, _ = st.columns([2, 4])
    with col_samples:
        sample = st.selectbox(
            "Load sample email:",
            ["(none)", "sample1.txt — FX Settlement Failure", "sample2.txt — Bond Price Mismatch (HITL)"],
        )

    email_text = ""
    if sample != "(none)":
        filename = sample.split(" ")[0]
        email_text = _load_sample_email(filename)

    email_input = st.text_area(
        "Paste email content:",
        value=email_text,
        height=250,
        placeholder="Paste the client/counterparty email here...",
    )

    col_btn, col_info = st.columns([2, 4])
    with col_btn:
        submit_clicked = st.button("🚀 Start Investigation", type="primary", use_container_width=True)

    if submit_clicked:
        if not email_input.strip():
            st.error("Please paste an email to investigate.")
        else:
            try:
                r = requests.post(
                    f"{BACKEND_URL}/api/investigate",
                    json={"email_content": email_input, "email_metadata": {}},
                    timeout=10,
                )
                if r.ok:
                    case = r.json()
                    case_id = case["case_id"]
                    st.session_state.cases[case_id] = case
                    st.session_state.active_case_id = case_id
                    st.session_state.polling = True
                    st.success(f"Investigation started! Case ID: `{case_id}`")
                    st.info("Switch to the **Case Details** tab to monitor progress.")
                else:
                    st.error(f"Failed to start investigation: {r.text}")
            except requests.RequestException as e:
                st.error(f"Cannot reach backend at `{BACKEND_URL}`: {e}")

# ---- Tab 2: Case Details ----
with tab_case:
    active_id = st.session_state.active_case_id

    if not active_id:
        st.info("Select a case from the sidebar or start a new investigation.")
    else:
        # Poll for updates
        case = _fetch_case(active_id)
        if case:
            st.session_state.cases[active_id] = case

        case = st.session_state.cases.get(active_id, {})
        status = case.get("status", "unknown")

        # Header
        col_ref, col_status, col_refresh = st.columns([3, 2, 1])
        with col_ref:
            st.subheader(f"📁 {case.get('case_reference') or active_id[:8]}")
        with col_status:
            st.markdown(f"**Status:** {_badge_html(status)}", unsafe_allow_html=True)
        with col_refresh:
            if st.button("🔄", help="Refresh"):
                case = _fetch_case(active_id)
                if case:
                    st.session_state.cases[active_id] = case
                    st.rerun()

        st.caption(
            f"Dispute: `{case.get('dispute_category', 'N/A')}` | "
            f"Resolution confidence: {(case.get('entity_resolution_confidence') or 0):.0%} | "
            f"Created: {case.get('created_at', 'N/A')[:19]}"
        )

        # Running spinner
        if status == "running":
            with st.spinner("Investigation in progress..."):
                time.sleep(2)
            st.rerun()

        # HITL Panel
        elif status == "awaiting_review":
            st.warning("⚠️ **Human Review Required** — Entity resolution confidence is below threshold.")

            hitl = case.get("hitl_payload") or {}
            st.markdown(f"**{hitl.get('message', 'Please review the extracted entities.')}**")

            with st.expander("📋 Extracted Entities", expanded=True):
                entities = hitl.get("extracted_entities", {})
                for k, v in entities.items():
                    if v is not None:
                        st.write(f"**{k}:** {v}")

            with st.expander("🔗 Resolved Entities (attempted)", expanded=False):
                resolved = hitl.get("resolved_entities", {})
                trade = resolved.get("trade") or {}
                if trade:
                    st.write(f"**Trade found:** {trade.get('trade_id')} — {trade.get('instrument')}")
                    st.write(f"**Status:** {trade.get('status')}")
                else:
                    st.write("No trade match found.")

            st.markdown("---")
            feedback = st.text_area(
                "Your feedback / correction:",
                placeholder=(
                    "E.g.: 'Confirmed, entities look correct'\n"
                    "Or: 'Trade ID should be TRD-2026-00143'\n"
                    "Or: 'Counterparty is JPMorgan Chase Bank N.A.'"
                ),
                height=120,
            )

            col_approve, col_reject = st.columns(2)
            with col_approve:
                if st.button("✅ Submit & Resume Investigation", type="primary", use_container_width=True):
                    if not feedback.strip():
                        st.error("Please provide feedback before submitting.")
                    else:
                        try:
                            r = requests.post(
                                f"{BACKEND_URL}/api/cases/{active_id}/review",
                                json={"feedback": feedback},
                                timeout=10,
                            )
                            if r.ok:
                                st.session_state.cases[active_id] = r.json()
                                st.success("Feedback submitted! Investigation resuming...")
                                time.sleep(1)
                                st.rerun()
                            else:
                                st.error(f"Failed to submit review: {r.text}")
                        except requests.RequestException as e:
                            st.error(f"Error: {e}")

        # Completed — show report
        elif status == "completed":
            report = case.get("output_report")
            if report:
                st.success("✅ Investigation Complete")
                with st.container():
                    st.markdown(report)
                st.divider()
                st.download_button(
                    label="📥 Download Report",
                    data=report,
                    file_name=f"{case.get('case_reference', active_id[:8])}-report.md",
                    mime="text/markdown",
                    use_container_width=True,
                )
            else:
                st.info("Report is being generated...")
                time.sleep(2)
                st.rerun()

        # Failed
        elif status == "failed":
            st.error("❌ Investigation failed. Check backend logs for details.")

        else:
            st.info(f"Status: {status}")
