"""In-memory case store — shared between the API and Streamlit UI.

Thread-safe using asyncio.Lock for async contexts and a regular dict
as backing storage. In production this would be replaced by a database.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from trade_investigation.models.schemas import CaseStatus, InvestigationCase


class CaseStore:
    """Singleton in-memory store for investigation cases."""

    def __init__(self) -> None:
        self._cases: dict[str, InvestigationCase] = {}
        self._lock = asyncio.Lock()

    async def save(self, case: InvestigationCase) -> InvestigationCase:
        async with self._lock:
            self._cases[case.case_id] = case
        return case

    async def get(self, case_id: str) -> Optional[InvestigationCase]:
        async with self._lock:
            return self._cases.get(case_id)

    async def list_all(self) -> list[InvestigationCase]:
        async with self._lock:
            return list(self._cases.values())

    async def list_by_status(self, status: CaseStatus) -> list[InvestigationCase]:
        async with self._lock:
            return [c for c in self._cases.values() if c.status == status]

    async def delete(self, case_id: str) -> bool:
        async with self._lock:
            if case_id in self._cases:
                del self._cases[case_id]
                return True
            return False

    def save_sync(self, case: InvestigationCase) -> InvestigationCase:
        """Synchronous save for use outside async contexts (e.g. Streamlit)."""
        self._cases[case.case_id] = case
        return case

    def get_sync(self, case_id: str) -> Optional[InvestigationCase]:
        return self._cases.get(case_id)

    def list_all_sync(self) -> list[InvestigationCase]:
        return list(self._cases.values())

    def list_by_status_sync(self, status: CaseStatus) -> list[InvestigationCase]:
        return [c for c in self._cases.values() if c.status == status]


# Module-level singleton
case_store = CaseStore()
