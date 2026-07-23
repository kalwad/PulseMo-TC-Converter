"""Build TC2 workbook blocks from GUI proposed steps."""

from __future__ import annotations

import re
from collections import OrderedDict
from collections.abc import Sequence

from hil_test_case_converter.pipeline.models import PipelineStep, TestCaseBlock


def proposed_steps_to_tc2_blocks(steps: Sequence[object]) -> list[TestCaseBlock]:
    """Group flat GUI steps into TC1/TC2/… blocks for workbook export.

    Steps are grouped by ``notes`` (preferred: output TC id such as ``TC1``) and
    fall back to source row when notes are empty. Group order follows first
    appearance in the proposal list.
    """

    groups: OrderedDict[str, list[PipelineStep]] = OrderedDict()
    for index, step in enumerate(steps, start=1):
        if not bool(getattr(step, "active", True)):
            continue
        function = str(getattr(step, "function", "") or "").strip()
        if not function or function == "empty":
            continue
        notes = str(getattr(step, "notes", "") or "").strip()
        source_row = getattr(step, "source_row", None)
        key = notes or (f"row-{source_row}" if source_row is not None else f"step-{index}")
        groups.setdefault(key, []).append(
            PipelineStep(
                function=function,
                p1=str(getattr(step, "p1", "") or ""),
                p2=str(getattr(step, "p2", "") or ""),
                p3=str(getattr(step, "p3", "") or ""),
                p4=str(getattr(step, "p4", "") or ""),
                p5=str(getattr(step, "p5", "") or ""),
            )
        )

    blocks: list[TestCaseBlock] = []
    for ordinal, (key, group_steps) in enumerate(groups.items(), start=1):
        if re.fullmatch(r"TC\d+", key, flags=re.IGNORECASE):
            tc_id = key.upper()
        else:
            tc_id = f"TC{ordinal}"
        blocks.append(TestCaseBlock(tc_id=tc_id, steps=group_steps))
    return blocks
