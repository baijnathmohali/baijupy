"""Tests for the in-memory case store."""

import pytest
import pytest_asyncio

from trade_investigation.models.schemas import CaseStatus, InvestigationCase, TradeCategory
from trade_investigation.store import CaseStore


@pytest.fixture
def store() -> CaseStore:
    """Fresh store instance per test."""
    return CaseStore()


@pytest.fixture
def a_case() -> InvestigationCase:
    return InvestigationCase(
        case_id="CASE-AAA00001",
        source="api",
        raw_input="Test query",
        category=TradeCategory.GENERAL_QUERY,
        status=CaseStatus.OPEN,
    )


@pytest.fixture
def another_case() -> InvestigationCase:
    return InvestigationCase(
        case_id="CASE-BBB00002",
        source="email",
        raw_input="Settlement failed.",
        category=TradeCategory.SETTLEMENT_DISPUTE,
        status=CaseStatus.IN_PROGRESS,
    )


class TestSyncOperations:
    def test_save_and_get(self, store, a_case):
        store.save_sync(a_case)
        retrieved = store.get_sync(a_case.case_id)
        assert retrieved is not None
        assert retrieved.case_id == a_case.case_id

    def test_get_nonexistent_returns_none(self, store):
        assert store.get_sync("CASE-NOTHERE") is None

    def test_list_all_empty(self, store):
        assert store.list_all_sync() == []

    def test_list_all_returns_saved_cases(self, store, a_case, another_case):
        store.save_sync(a_case)
        store.save_sync(another_case)
        cases = store.list_all_sync()
        assert len(cases) == 2

    def test_list_by_status(self, store, a_case, another_case):
        store.save_sync(a_case)       # OPEN
        store.save_sync(another_case) # IN_PROGRESS
        open_cases = store.list_by_status_sync(CaseStatus.OPEN)
        assert len(open_cases) == 1
        assert open_cases[0].case_id == a_case.case_id

    def test_update_case(self, store, a_case):
        store.save_sync(a_case)
        a_case.status = CaseStatus.RESOLVED
        store.save_sync(a_case)
        retrieved = store.get_sync(a_case.case_id)
        assert retrieved.status == CaseStatus.RESOLVED


@pytest.mark.asyncio
class TestAsyncOperations:
    async def test_save_and_get(self, store, a_case):
        await store.save(a_case)
        retrieved = await store.get(a_case.case_id)
        assert retrieved is not None
        assert retrieved.case_id == a_case.case_id

    async def test_get_nonexistent(self, store):
        result = await store.get("CASE-MISSING")
        assert result is None

    async def test_list_all(self, store, a_case, another_case):
        await store.save(a_case)
        await store.save(another_case)
        cases = await store.list_all()
        assert len(cases) == 2

    async def test_list_by_status(self, store, a_case, another_case):
        await store.save(a_case)
        await store.save(another_case)
        in_progress = await store.list_by_status(CaseStatus.IN_PROGRESS)
        assert len(in_progress) == 1
        assert in_progress[0].case_id == another_case.case_id

    async def test_delete_existing(self, store, a_case):
        await store.save(a_case)
        deleted = await store.delete(a_case.case_id)
        assert deleted is True
        assert await store.get(a_case.case_id) is None

    async def test_delete_nonexistent(self, store):
        deleted = await store.delete("CASE-NOTHERE")
        assert deleted is False
