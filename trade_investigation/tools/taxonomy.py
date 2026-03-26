"""Trade lifecycle event taxonomy tool.

Classifies a trade entity into its current lifecycle stage based on
available evidence flags.
"""

from trade_investigation.models.schemas import TradeLifecycleStage


# Maps (booked, confirmed, settled, reconciled, disputed) → lifecycle stage
_STAGE_RULES: list[tuple[tuple[bool, ...], TradeLifecycleStage]] = [
    ((True,  True,  True,  True,  False), TradeLifecycleStage.RESOLUTION),
    ((True,  True,  True,  True,  True),  TradeLifecycleStage.DISPUTE),
    ((True,  True,  True,  False, False), TradeLifecycleStage.RECONCILIATION),
    ((True,  True,  True,  False, True),  TradeLifecycleStage.DISPUTE),
    ((True,  True,  False, False, False), TradeLifecycleStage.SETTLEMENT),
    ((True,  True,  False, False, True),  TradeLifecycleStage.DISPUTE),
    ((True,  False, False, False, False), TradeLifecycleStage.CONFIRMATION),
    ((False, False, False, False, False), TradeLifecycleStage.TRADE_BOOKING),
]


def classify_trade_event(
    booked: bool = False,
    confirmed: bool = False,
    settled: bool = False,
    reconciled: bool = False,
    disputed: bool = False,
) -> dict:
    """Classify the current trade lifecycle stage.

    Args:
        booked: Whether the trade has been booked in the system.
        confirmed: Whether the trade has been confirmed by counterparty.
        settled: Whether settlement has completed.
        reconciled: Whether the trade has been reconciled.
        disputed: Whether there is an active dispute.

    Returns:
        dict with 'stage' (lifecycle stage name) and 'description'.
    """
    key = (booked, confirmed, settled, reconciled, disputed)
    stage = TradeLifecycleStage.TRADE_BOOKING  # default

    for rule_key, rule_stage in _STAGE_RULES:
        if key == rule_key:
            stage = rule_stage
            break

    descriptions = {
        TradeLifecycleStage.TRADE_BOOKING:   "Trade has been initiated but not yet confirmed.",
        TradeLifecycleStage.CONFIRMATION:    "Trade is awaiting counterparty confirmation.",
        TradeLifecycleStage.SETTLEMENT:      "Trade is confirmed and pending settlement.",
        TradeLifecycleStage.RECONCILIATION:  "Trade is settled and undergoing reconciliation.",
        TradeLifecycleStage.DISPUTE:         "Trade has an active dispute requiring investigation.",
        TradeLifecycleStage.RESOLUTION:      "Trade dispute has been resolved.",
    }

    return {
        "stage": stage.value,
        "description": descriptions[stage],
    }


LIFECYCLE_SEQUENCE = [
    TradeLifecycleStage.TRADE_BOOKING,
    TradeLifecycleStage.CONFIRMATION,
    TradeLifecycleStage.SETTLEMENT,
    TradeLifecycleStage.RECONCILIATION,
    TradeLifecycleStage.DISPUTE,
    TradeLifecycleStage.RESOLUTION,
]
