"""Streamlit UI for the Trade Investigation System.

Run with:
    streamlit run trade_investigation/ui/streamlit_app.py

Tabs:
  1. Submit Query    — MO User enters email/chat text for investigation
  2. All Cases       — View and filter all investigation cases
  3. Pending Review  — Human-in-the-loop approval queue
  4. Case Details    — Deep-dive into a specific case
"""

from __future__ import annotations

import os
import sys
import time
import threading
from datetime import datetime

import streamlit as st

# Allow running from repo root without installing as a package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from trade_investigation.api.app import (
    _mock_investigation,
    _run_investigation_pipeline,
)
from trade_investigation.icgm.case_manager import (
    categorize_and_route,
    close_case,
    create_case,
    flag_for_human_review,
    generate_email_response,
)
from trade_investigation.models.schemas import (
    CaseStatus,
    InvestigationOutput,
    ReviewDecision,
    TradeCategory,
)
from trade_investigation.store import case_store

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Trade Investigation System",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("🏦 Trade Investigation")
    st.caption("AI-powered | Google ADK")
    st.divider()

    pending_count = len(case_store.list_by_status_sync(CaseStatus.PENDING_REVIEW))
    if pending_count > 0:
        st.warning(f"⚠️ {pending_count} case(s) pending review")

    all_cases = case_store.list_all_sync()
    st.metric("Total Cases", len(all_cases))
    st.metric(
        "Resolved",
        len([c for c in all_cases if c.status == CaseStatus.RESOLVED]),
    )
    st.metric("Pending Review", pending_count)

    st.divider()
    if st.button("🔄 Refresh"):
        st.rerun()

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------

tab1, tab2, tab3, tab4 = st.tabs([
    "📝 Submit Query",
    "📋 All Cases",
    "👤 Pending Review",
    "🔍 Case Details",
])


# ===========================================================================
# TAB 1 — Submit Query
# ===========================================================================

with tab1:
    st.header("Submit Trade Investigation Query")
    st.caption("Enter an email or chat message from a client or counterparty.")

    col1, col2 = st.columns([3, 1])

    with col1:
        query_text = st.text_area(
            "Query / Email Text",
            height=180,
            placeholder=(
                "e.g. Client ABC Corp reports that trade TRD-20240315-001, "
                "an EUR/USD FX Forward booked on 15 March for USD 1,000,000, "
                "has not settled. Please investigate and advise."
            ),
        )

    with col2:
        st.write("**Quick Examples**")
        if st.button("Settlement Failure"):
            st.session_state["example_query"] = (
                "Client ABC Corp reports trade TRD-20240315-001, an EUR/USD FX Forward "
                "booked on 15 March 2024 for USD 1,000,000, settlement date 17 March, "
                "has not settled. Please investigate urgently."
            )
            st.rerun()
        if st.button("Confirmation Mismatch"):
            st.session_state["example_query"] = (
                "We have not received counterparty confirmation for trade "
                "TRD-20240320-002 with XYZ Bank. There appears to be a confirmation "
                "mismatch. Please review."
            )
            st.rerun()
        if st.button("General Query"):
            st.session_state["example_query"] = (
                "Please provide an update on the status of trade TRD-20240301-003 "
                "with DEF Capital."
            )
            st.rerun()

    # Load example into text area
    if "example_query" in st.session_state:
        query_text = st.session_state.pop("example_query")
        st.rerun()

    source = st.selectbox("Source", ["email", "chat", "api"])

    if st.button("🚀 Investigate", type="primary", disabled=not query_text.strip()):
        with st.spinner("Creating case and running investigation..."):
            # Create and categorize case
            case = create_case(query_text.strip(), source=source)
            categorize_and_route(case)
            case_store.save_sync(case)

            # Run mock/real investigation
            api_key = os.getenv("GOOGLE_API_KEY")
            output: InvestigationOutput = _mock_investigation(case.case_id, query_text)

            if output.requires_human_review:
                flag_for_human_review(case)
                case.conclusion = output
            else:
                close_case(case, output)

            case_store.save_sync(case)

        st.success(f"Investigation complete! Case ID: **{case.case_id}**")

        # Results display
        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Verdict", output.verdict)
        col_b.metric("Confidence", f"{output.confidence:.0%}")
        col_c.metric(
            "Status",
            "⚠️ Pending Review" if output.requires_human_review else "✅ Resolved",
        )

        with st.expander("📄 Explanation", expanded=True):
            st.write(output.explanation)

        with st.expander("✅ Recommended Action"):
            st.write(output.recommended_action)

        with st.expander("📧 Draft Email to Client"):
            st.text(generate_email_response(case))

        if output.requires_human_review:
            st.warning(
                "This case has been flagged for human review. "
                "Go to the **Pending Review** tab to approve or reject."
            )


# ===========================================================================
# TAB 2 — All Cases
# ===========================================================================

with tab2:
    st.header("All Investigation Cases")

    cases = case_store.list_all_sync()

    if not cases:
        st.info("No cases yet. Submit a query in the **Submit Query** tab.")
    else:
        # Filter controls
        col1, col2 = st.columns(2)
        with col1:
            status_filter = st.selectbox(
                "Filter by Status",
                ["All"] + [s.value for s in CaseStatus],
            )
        with col2:
            category_filter = st.selectbox(
                "Filter by Category",
                ["All"] + [c.value for c in TradeCategory],
            )

        # Apply filters
        filtered = cases
        if status_filter != "All":
            filtered = [c for c in filtered if c.status.value == status_filter]
        if category_filter != "All":
            filtered = [
                c for c in filtered
                if c.category and c.category.value == category_filter
            ]

        filtered = sorted(filtered, key=lambda x: x.created_at, reverse=True)
        st.caption(f"Showing {len(filtered)} of {len(cases)} cases")

        # Table
        for case in filtered:
            status_icon = {
                CaseStatus.OPEN: "🟡",
                CaseStatus.IN_PROGRESS: "🔵",
                CaseStatus.PENDING_REVIEW: "🟠",
                CaseStatus.RESOLVED: "🟢",
                CaseStatus.CLOSED: "⚫",
            }.get(case.status, "⚪")

            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([2, 2, 2, 2])
                c1.write(f"**{case.case_id}**")
                c2.write(f"{status_icon} {case.status.value.replace('_', ' ').title()}")
                c3.write(
                    case.category.value.replace("_", " ").title()
                    if case.category else "—"
                )
                c4.write(case.created_at[:16].replace("T", " "))

                if case.conclusion:
                    st.caption(f"Verdict: {case.conclusion.verdict} | Confidence: {case.conclusion.confidence:.0%}")


# ===========================================================================
# TAB 3 — Pending Review (Human-in-the-loop)
# ===========================================================================

with tab3:
    st.header("👤 Human-in-the-Loop Review Queue")
    st.caption(
        "Cases flagged by the AI for human review due to low confidence "
        "or complex situations requiring MO expert judgment."
    )

    pending_cases = case_store.list_by_status_sync(CaseStatus.PENDING_REVIEW)

    if not pending_cases:
        st.success("No cases pending review. Queue is clear.")
    else:
        st.info(f"{len(pending_cases)} case(s) awaiting your decision.")

        for case in pending_cases:
            with st.expander(
                f"🟠 {case.case_id} — {case.category.value.replace('_', ' ').title() if case.category else 'Unknown'}",
                expanded=True,
            ):
                st.write("**Original Query:**")
                st.info(case.raw_input)

                if case.conclusion:
                    col1, col2 = st.columns(2)
                    col1.metric("Verdict", case.conclusion.verdict)
                    col2.metric("AI Confidence", f"{case.conclusion.confidence:.0%}")
                    st.write("**AI Explanation:**")
                    st.write(case.conclusion.explanation)
                    st.write("**AI Recommended Action:**")
                    st.write(case.conclusion.recommended_action)

                st.divider()
                st.write("**Your Decision:**")

                reviewer_id = st.text_input(
                    "Reviewer ID",
                    value="mo_user",
                    key=f"reviewer_{case.case_id}",
                )
                reviewer_notes = st.text_area(
                    "Notes",
                    placeholder="Add any notes or comments for the record...",
                    key=f"notes_{case.case_id}",
                )

                col_approve, col_reject = st.columns(2)

                if col_approve.button(
                    "✅ Approve & Resolve",
                    key=f"approve_{case.case_id}",
                    type="primary",
                ):
                    decision = ReviewDecision(
                        approved=True,
                        reviewer_id=reviewer_id,
                        reviewer_notes=reviewer_notes,
                    )
                    case.review = decision
                    case.status = CaseStatus.RESOLVED
                    case_store.save_sync(case)
                    st.success(f"Case {case.case_id} approved and resolved.")
                    st.rerun()

                if col_reject.button(
                    "❌ Reject & Re-investigate",
                    key=f"reject_{case.case_id}",
                ):
                    decision = ReviewDecision(
                        approved=False,
                        reviewer_id=reviewer_id,
                        reviewer_notes=reviewer_notes,
                    )
                    case.review = decision
                    case.status = CaseStatus.IN_PROGRESS
                    case.conclusion = None
                    case_store.save_sync(case)
                    st.warning(
                        f"Case {case.case_id} rejected and returned to IN_PROGRESS."
                    )
                    st.rerun()


# ===========================================================================
# TAB 4 — Case Details
# ===========================================================================

with tab4:
    st.header("🔍 Case Details")

    all_case_ids = [c.case_id for c in case_store.list_all_sync()]

    if not all_case_ids:
        st.info("No cases yet. Submit a query first.")
    else:
        selected_id = st.selectbox("Select Case", all_case_ids)
        case = case_store.get_sync(selected_id)

        if case:
            # Header
            status_colors = {
                CaseStatus.OPEN: "🟡",
                CaseStatus.IN_PROGRESS: "🔵",
                CaseStatus.PENDING_REVIEW: "🟠",
                CaseStatus.RESOLVED: "🟢",
                CaseStatus.CLOSED: "⚫",
            }
            col1, col2, col3 = st.columns(3)
            col1.metric("Case ID", case.case_id)
            col2.metric(
                "Status",
                f"{status_colors.get(case.status, '⚪')} {case.status.value.upper()}",
            )
            col3.metric("Source", case.source.upper())

            st.divider()

            # Original query
            with st.expander("📩 Original Query", expanded=True):
                st.write(case.raw_input)

            # Category
            st.write(
                f"**Category:** "
                f"{case.category.value.replace('_', ' ').title() if case.category else 'Not categorized'}"
            )
            st.write(f"**Created:** {case.created_at[:19].replace('T', ' ')}")
            st.write(f"**Updated:** {case.updated_at[:19].replace('T', ' ')}")

            # Investigation output
            if case.conclusion:
                st.divider()
                st.subheader("Investigation Results")

                col_a, col_b = st.columns(2)
                col_a.metric("Verdict", case.conclusion.verdict)
                col_b.metric("Confidence", f"{case.conclusion.confidence:.0%}")

                st.write("**Explanation:**")
                st.write(case.conclusion.explanation)

                st.write("**Recommended Action:**")
                st.success(case.conclusion.recommended_action)

                if case.conclusion.requires_human_review:
                    st.warning("This case was flagged for human review.")

            # Review decision
            if case.review:
                st.divider()
                st.subheader("Review Decision")
                approved_label = "✅ Approved" if case.review.approved else "❌ Rejected"
                st.write(f"**Decision:** {approved_label}")
                st.write(f"**Reviewer:** {case.review.reviewer_id}")
                st.write(f"**Notes:** {case.review.reviewer_notes or '—'}")
                st.write(f"**Reviewed at:** {case.review.reviewed_at[:19].replace('T', ' ')}")

            # Email draft
            st.divider()
            st.subheader("📧 Client Email Draft")
            st.text(generate_email_response(case))
