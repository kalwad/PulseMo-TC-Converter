# Conversion Studio (Pulsemo)

Desktop app that converts customer **BMS Excel test procedures** into company
**TC2** layout using a **local Qwen model** via [Ollama](https://ollama.com/).

| | |
|---|---|
| **Brand** | Pulsemo |
| **Product** | Conversion Studio |
| **Version** | `1.0.0` |
| **Status** | Supervised pilot / investor demos — **not** a signed OEM ship |
| **Repo** | https://github.com/kalwad/PulseMo-TC-Converter.git |

**What 1.0.0 means:** BMS-only supervised local conversion is production-hardened
(audit trail, export gates, file logs, sheet-scoped case selection, JSON salvage).
It does **not** mean a signed Windows installer, unattended fleet deployment, or
an accuracy SLA.

> Archived 0.1 UI review notes (`UI_SPEC_REVIEW.md`, `manager_review/`) are
> obsolete. **This README is the source of truth.**

---

## Who this is for

- Internal / investor **supervised demos** of BMS → TC2 with live local AI
- Engineers converting **small selected batches** with human Review before export

**Not for:** arbitrary customer Excel formats, unattended full-workbook runs
(~685 cases), or claiming procedure correctness without an engineer in the loop.

---

## What the app does

Conversion Studio is a **PySide6 desktop workflow** around one job:

> Read BMS procedure cases → convert each with local Qwen → review TC2 steps → export a real TC2 workbook + audit trail.

### End-to-end flow

1. **Load** the company BMS workbook (`BMS_Test_Procedures_LB_6B_CR7.xlsx`) — all procedure sheets (~685 cases / 11 sheets).
2. **Select** cases safely:
   - Default: **1 Impact Response case** (`TC_ImpactResponse_001`, Excel row 12) for a demo-safe live Convert.
   - Row ranges are scoped to a **Procedure sheet** (Excel row numbers repeat on every sheet).
   - “Use all cases” asks for confirmation (a full live run can take many hours).
3. **Convert** with live local Qwen (one case at a time; cancel interrupts the Ollama stream).
4. Apply light **deterministic repair** (arity, aliases, waits, revert) — not gold overwrite.
5. **Review** company-standard naming/compliance (functions/signals). Review unlocks only after at least one case succeeds.
6. **Export** a real TC2-layout `.xlsx` (+ optional `.compliance.json`).
7. Write a **conversion audit JSON** under `Documents/HIL Exports/audit/`.

### What it is not

- Not a universal “any company Excel” converter — input must be BMS-shaped (recognized headers).
- Not gold-answer scoring — `TC2.xlsx` is a **format sample**, not expected answers per case.
- Not unattended accuracy — human Review is required before releasing procedures.

---

## Quick start (development)

Requires **Python 3.11** (not 3.12+), **[Ollama](https://ollama.com/)**, and the two local
workbooks at the repo root (they are **not** in git — copy them onto your machine):

- `BMS_Test_Procedures_LB_6B_CR7.xlsx`
- `TC2.xlsx`

Or set `HIL_DATA_DIR` to a folder that contains them (or a `workbooks/` subfolder).

### 1. One-time setup

**macOS / Linux:**

```bash
cd /path/to/TestCaseConversion
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
ollama pull qwen3:4b               # fast demos (~15–30s/case when warm)
# ollama pull qwen3:14b            # more reliable JSON (~1–2 min/case)
```

**Windows PowerShell:**

```powershell
cd C:\path\to\TestCaseConversion
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
ollama pull qwen3:4b
```

### 2. Open the GUI (every time)

Start Ollama in one terminal, then launch Conversion Studio in another.

**macOS / Linux:**

```bash
# Terminal A — keep this running
ollama serve

# Terminal B — opens the Conversion Studio window
cd /path/to/TestCaseConversion
source .venv/bin/activate
python -m hil_test_case_converter
```

**Windows PowerShell:**

```powershell
# Terminal A — keep this running
ollama serve

# Terminal B — opens the Conversion Studio window
cd C:\path\to\TestCaseConversion
.\.venv\Scripts\Activate.ps1
python -m hil_test_case_converter
```

If the window does not appear, make sure you are **not** setting `QT_QPA_PLATFORM=offscreen`
(that mode is for automated tests only).

### 3. Smoke-check Convert

Settings → pick **Qwen3 4B** or **14B** → Input → Impact Response rows **12–12** →
Convert. Run activity should show each case’s duration as it finishes.

---

## Investor / boss demo script (supervised)

Use a **single case** so Convert finishes while people are watching:

1. Settings → model **Qwen3 4B** for speed (~30s) or **Qwen3 14B** for reliability (~90s+) → Save and check.
2. Input → Procedure sheet **Impact Response** → rows **12–12** → confirm **1 case** (app defaults here).
3. Configure → Convert → wait for steps → Review → Export.
4. Optional: open the audit JSON under `Documents/HIL Exports/audit/`.

**Do not** click “Use all populated rows” during a live demo.

Talking points:

- Local-only AI (Ollama loopback) — no cloud model calls.
- Sheet-scoped selection prevents “row 12 on every sheet” accidents.
- Export stays blocked if Convert had case failures.
- Review checks naming/format compliance, not “the procedure is correct.”

---

## Modes

| Mode | How you get it | Behavior |
|------|----------------|----------|
| **BMS Mode** (default app) | `python -m hil_test_case_converter` | Live workbook → Qwen → TC2 write |
| **Demo Mode** | Tests / `create_application(use_gold_workspace=False)` | Sample data; simulated export |

If the BMS workbook **fails to load**, the app stays in BMS Mode and **blocks
Convert** with an error. It does **not** silently fall back to Demo Mode.

---

## UI map

Primary workflow (left rail):

| Step | Page | Purpose |
|------|------|---------|
| 1 | **Input** | Workbook preview + case selection (procedure sheet + Excel row range) |
| 2 | **Configure** | BMS readiness / naming options (domain fixed to BMS) |
| 3 | **Convert** | Live Qwen run, progress, activity log (local wall-clock times) |
| 4 | **Review** | Edit/inspect proposed TC2 steps; locked until a case succeeds |
| 5 | **Export** | Write TC2 `.xlsx`; blocked on Convert failures / critical findings |

Supporting pages: Dashboard, Libraries (live BMS YAML functions), AI & Knowledge
(shell — not productized RAG for BMS), Settings (theme, Ollama endpoint/model).

---

## Architecture

```
src/hil_test_case_converter/
  app.py                 # GUI entry (BMS Mode)
  core/                  # AppState, services, audit, logging, live worker
  pipeline/              # BMS reader, Qwen converter, repair, TC2 I/O
  domains/bms/           # functions.yaml, variables.yaml, prompts, rules
  domains/adas|charging/ # stubs (dev-only via include_stubs; not in GUI)
  ui/                    # PySide6 shell + pages
```

**Data flow:** Excel → `NormalizedTestCase` → `QwenConverter` (Ollama JSON schema)
→ JSON salvage/retry if needed → `repair_steps` → Review/compliance →
`write_tc2_workbook` → audit JSON.

**Important flags**

- GUI live path: `prefer_canonical_repair=False` (real model output + light repair)
- CLI `pipeline/run.py` defaults the same; pass `--prefer-canonical-repair` only
  for evaluation — do not treat CLI gold % as free-form Qwen quality
- Live Convert HTTP timeout: **300s** per model call (supports 14B timings)

---

## Models (local Ollama only)

Approved profiles (Settings + AI & Knowledge share one mapping):

| UI label | Ollama tag | Notes |
|----------|------------|--------|
| Qwen3 4B | `qwen3:4b` | **Fast demos** · ~15–30s/case when warm · less reliable JSON |
| Qwen3 8B | `qwen3:8b` | Balanced quality / speed |
| Qwen3 14B Q4_K_M | `qwen3:14b` | **Default / reliability** · often ~1–2 min/case |
| Qwen3.6 27B | `qwen3.6:27b` | Not recommended for Convert · must `ollama pull` |

Only **loopback** endpoints are allowed (`127.0.0.1` / `localhost`).
Model cannot be changed while Convert is running.

```bash
ollama pull qwen3:14b
ollama pull qwen3:4b
# optional:
ollama pull qwen3:8b
ollama pull qwen3.6:27b
```

Convert includes **JSON salvage** (markdown fences / embedded objects) and **one
automatic retry** when the model returns non-JSON. Failures store a truncated
`raw_response` in the audit when available.

---

## Workbooks & paths

**Not in GitHub.** Customer Excel inputs, TC2 format samples, templates, and
generated artifacts are **local-only** (ignored via `.gitignore`). Keep them on
your machine / private share; never commit `*.xlsx` or `artifacts/` dumps.

Required local files (place at repo root or under `workbooks/`):

- `BMS_Test_Procedures_LB_6B_CR7.xlsx` — customer procedures
- `TC2.xlsx` — **format sample** (layout reference), not gold answers per case

Search order (`HIL_DATA_DIR`, exe dir, repo root, `workbooks/`, `assets/workbooks/`).
Windows packaging copies both into `workbooks/` next to the executable (build
machine must already have the local workbooks). Pipeline tests that need these
files skip automatically when they are absent.

Runtime outputs (created on use):

| Path | Contents |
|------|----------|
| `Documents/HIL Exports/` | TC2 exports |
| `Documents/HIL Exports/audit/` | Per-Convert JSON audit trail |
| `Documents/HIL Exports/logs/conversion-studio.log` | Rotating application log |

---

## Selection details (important)

BMS workbooks reuse the same Excel row numbers on every procedure sheet
(row 12 ≈ case 001 on Impact Response, SOC, SOH, …).

| Control | Meaning |
|---------|---------|
| **Procedure sheet** | Which Excel tab the row range applies to |
| **Start / End row** | Inclusive Excel row numbers **on that sheet only** |
| Impact Response · 12–12 | Exactly `TC_ImpactResponse_001` (1 case) |
| Rows 12–13 with **no** sheet scope (old bug) | Would have selected ~22 cases |

---

## Accuracy & performance

- **4B:** ~15–30s/case when warm (good for live demos if Convert succeeds)
- **14B:** often ~1–2 min/case (more reliable structured JSON)
- Keep batches small on purpose
- **Converting all ~685 cases is not practical** in one run (hours of wall time)
- Review checks **naming/format compliance**, not “Qwen got the procedure right”
- **Human review is required** before releasing converted procedures
- Case failures block Export until Convert succeeds with zero failures
- Naming “review required” findings stay visible in Review; only **critical**
  findings block Export (plus Convert failures / missing steps)

BMS header aliases accepted (examples): Test Case No., Requirement ID, Performance
Objective, Test Name Procedure, Acceptance Criteria. Wrong schemas fail to parse.

---

## Packaging (Windows)

See [packaging/windows/PACKAGING.md](packaging/windows/PACKAGING.md).

```powershell
.\packaging\windows\build_windows.ps1 -Clean
```

The build is intended to include:

- `workbooks/BMS_Test_Procedures_LB_6B_CR7.xlsx`
- `workbooks/TC2.xlsx`
- `hil_test_case_converter/domains/**` (YAML + prompts)
- `assets/`

**Status:** packaging kit exists and is version-aligned to **1.0.0** (Conversion
Studio branding). A clean-machine signed installer has **not** been validated
in this macOS workspace. Treat shipping as a separate Windows release task
(signing, SmartScreen, legal, and the UI parity checklist in
[packaging/windows/PACKAGING.md](packaging/windows/PACKAGING.md)).

Windows UI is a hard requirement: bundled IBM Plex fonts must load from the
frozen `assets/fonts` tree, Documents paths use Windows Known Folders, and the
installer must be checked at 100/125/150% scaling before customer hand-off.

---

## Tests

```bash
python -m pytest
# optional live Ollama:
pytest -m ollama
```

Headless Qt uses `QT_QPA_PLATFORM=offscreen` (set in `tests/conftest.py`).

---

## Known limitations (honest)

| Topic | Status |
|-------|--------|
| Arbitrary non-BMS workbooks | Not supported |
| ADAS / Charging domains | Stubs only; hidden from production GUI |
| Document RAG / indexing | UI shell; not productized for BMS |
| Multi-user auth / roles | Not implemented (local single-user desktop) |
| CI / GitHub Actions | Pytest CI workflow present; Windows packaging still manual |
| Accuracy SLA | None — human Review required |
| Full-workbook convert | Too slow for production ops |
| Legal (Qt LGPL/commercial, Ollama/Qwen, Inno) | Needs org legal review before customer ship |
| Code signing | Out of band |

**Ready today for:** supervised engineer / investor demos from source (or an
internal unsigned Windows build), small selected batches, local Ollama, human
Review, real TC2 export with audit trail.

**Not ready for:** signed customer installer you can hand off and walk away,
unattended full-workbook conversion, enterprise auth/fleet, or guaranteed
procedure correctness.

---

## Supervised pilot checklist

1. `ollama serve` and pull an approved model (`qwen3:4b` and/or `qwen3:14b`)
2. Launch with the BMS workbook discoverable (`HIL_DATA_DIR` or repo root)
3. Confirm header badge shows **BMS MODE** (not Demo Mode)
4. Keep selection at **1 case** (or a tiny range on one Procedure sheet)
5. Configure → Convert → Review → Export
6. Confirm audit JSON under `Documents/HIL Exports/audit/` and logs under
   `Documents/HIL Exports/logs/`

Stay on the Input → Configure → Convert → Review → Export path. Treat
**AI & Knowledge** document/index UI as not productized for BMS.

Workbook source is resolved from install/data paths (or `HIL_DATA_DIR`); there
is no in-app “Open other customer Excel” picker in this release.

---

## Environment variables

| Variable | Purpose |
|----------|---------|
| `HIL_DATA_DIR` | Override root for workbook search |

---

## License / notices

See `LICENSES/` and `THIRD_PARTY_NOTICES.md`. Confirm Qt/PySide6, Ollama, and
model licenses with legal before redistribution.

---

## Repository

- App entry: `python -m hil_test_case_converter`
- Package: `hil-test-case-converter` (`pyproject.toml`)
- Remote: `https://github.com/kalwad/PulseMo-TC-Converter.git`
