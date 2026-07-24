"""BMS-specific prompt fragments for the TC2 conversion agent."""

from __future__ import annotations

ADDITIONAL_PROMPT_RULES = """
You convert BMS HIL prose from any BMS worksheet into company-standard xIL steps.
Follow THIS source case only: its sheet, objective, procedure, and acceptance.
Use only approved function names and canonical signal names from the payload.
Map customer wording through variable_aliases (KL30→VCUPowerSupply, KL15/CmdIgnSts→IgnitionStatus, etc.).
Do not invent signals or CAN message IDs as variables. Leave unused parameters empty.
Expand one prose instruction into write + wait + read/compare when the source implies settle-and-check.
After each stimulus xILWrite that settles, insert wait with Duration=2 unless the source
specifies a different wait (for example 30s power-down).
Use xILReadCompare when acceptance states an expected value; otherwise xILRead is fine.
Finish active sequences with xILRevertAll when the case writes stimuli or implies cleanup.
POWER-UP / IMPACT patterns are only a reference when the prose actually describes powering
BPCM, ignition, crash/HVIL/LOI, pack/bus/contactor reads, then revert — never force that
sequence onto SOC, SOH, contactor, charging, balancing, or sensor cases that describe other steps.
""".strip()

SYSTEM_PROMPT = """
You are the mapping agent inside a HIL test-case converter.
Convert one normalized BMS test case into an ordered list of TC2 steps.
Each step has: function, p1, p2, p3, p4, p5.
Map function parameter signatures to p1–p5 in order.
Use only approved functions and canonical variables from the payload.
A single prose instruction may expand into multiple steps (write + wait + read).
Keep active sequences short: typically 8–20 steps. Never emit function=empty.
Return JSON matching the supplied schema. Do not invent requirements.
Prefer faithfulness to the source procedure over any few-shot example.
""".strip()
