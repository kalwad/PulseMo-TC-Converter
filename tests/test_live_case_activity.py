"""Per-case conversion activity should appear as each case finishes."""

from __future__ import annotations

from datetime import datetime, timezone

from hil_test_case_converter.core.services import DemoWorkflowService
from hil_test_case_converter.core.state import AppState


def test_live_progress_logs_each_case_as_it_completes() -> None:
    state = AppState(use_gold_workspace=False)
    state.workspace_mode = "bms"
    state.conversion_case_timings = []
    service = DemoWorkflowService(
        state,
        clock=lambda: datetime(2026, 7, 24, 12, 0, tzinfo=timezone.utc),
    )
    before = len(state.activity_events)

    service._on_live_progress(
        50,
        "Case 1/2 · TC_ImpactResponse_001 · done in 12.3s",
        {
            "case_index": 1,
            "case_total": 2,
            "case_id": "TC_ImpactResponse_001",
            "case_elapsed": 12.3,
            "total_elapsed": 12.3,
            "stage": "complete_case",
            "last_case_seconds": 12.3,
            "step_count": 18,
            "ok": True,
        },
    )
    assert len(state.activity_events) == before + 1
    assert "TC_ImpactResponse_001: 12.3s · 18 steps" in state.activity_events[-1].message
    assert len(state.conversion_case_timings) == 1

    service._on_live_progress(
        100,
        "Case 2/2 · TC_ImpactResponse_002 · failed (4.0s)",
        {
            "case_index": 2,
            "case_total": 2,
            "case_id": "TC_ImpactResponse_002",
            "case_elapsed": 4.0,
            "total_elapsed": 16.3,
            "stage": "error",
            "error": "invalid JSON",
            "ok": False,
        },
    )
    assert len(state.activity_events) == before + 2
    assert "TC_ImpactResponse_002: failed after 4.0s · invalid JSON" in (
        state.activity_events[-1].message
    )
    assert len(state.conversion_case_timings) == 2

    # Mid-run "model" stages must not add activity lines.
    service._on_live_progress(
        0,
        "Case 1/2 · TC_ImpactResponse_001 · calling live Qwen…",
        {
            "case_index": 1,
            "case_total": 2,
            "case_id": "TC_ImpactResponse_001",
            "case_elapsed": 0.0,
            "total_elapsed": 0.0,
            "stage": "model",
        },
    )
    assert len(state.activity_events) == before + 2
