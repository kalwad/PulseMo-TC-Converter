# Conversion Studio (Pulsemo)

Desktop application that converts customer **BMS Excel test procedures** into
company **TC2** layout using a **local Qwen model** via
[Ollama](https://ollama.com/).

| | |
|---|---|
| **Brand** | Pulsemo |
| **Product** | Conversion Studio |
| **Version** | `1.0.0` |

**Scope of 1.0.0:** BMS-only supervised local conversion with audit trail, export
gates, application logs, sheet-scoped case selection, and JSON response salvage.
This release does **not** include a signed Windows installer, unattended fleet
deployment, or an accuracy SLA.

> Archived notes in `UI_SPEC_REVIEW.md` and `manager_review/` refer to an older
> prototype and are obsolete. **This README is the source of truth.**

---

## Intended use

- Engineers converting **selected BMS cases** with human Review before export
- Supervised local conversion using Ollama on the same machine

**Out of scope:** arbitrary non-BMS Excel formats, unattended full-workbook runs
(~685 cases), or releasing procedures without engineering review.

---

## What the application does

Conversion Studio is a PySide6 desktop workflow:

> Read BMS procedure cases → convert each with local Qwen → review TC2 steps → export a TC2 workbook and audit trail.

### Workflow

1. **Load** the BMS workbook (all procedure sheets).
2. **Select** cases:
   - Default: one Impact Response case (Excel row 12) for a controlled convert.
   - Row ranges are scoped to a **Procedure sheet** (Excel row numbers repeat on every sheet).
   - “Use all cases” requires confirmation (a full live run can take many hours).
3. **Convert** with local Qwen (one case at a time; cancel interrupts the Ollama stream).
4. Apply light **deterministic repair** (arity, aliases, waits, revert).
5. **Review** naming and format compliance. Review unlocks after at least one successful case.
6. **Export** a TC2-layout `.xlsx` (optional `.compliance.json`).
7. Write a **conversion audit JSON** under `Documents/HIL Exports/audit/`.

### Boundaries

- Input must be BMS-shaped (recognized headers); not a universal Excel converter.
- Reference TC2 layout is a **format sample**, not expected answers per case.
- Human Review is required before releasing converted procedures.

---

## How to run the GUI

Prerequisites:

1. This project folder on your machine.
2. **Python 3.11** and a one-time install (below).
3. **[Ollama](https://ollama.com/)** installed, with a model pulled (for example `qwen3:4b`).
4. The **required test input and output files** for this sample demo (place them in the project folder).

### First-time setup

**macOS / Linux**

```bash
cd ~/TestCaseConversion
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
ollama pull qwen3:4b
```

**Windows**

```powershell
cd C:\path\to\TestCaseConversion
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
ollama pull qwen3:4b
```

### Launch the application

1. Ensure **Ollama is running** (Ollama app, or `ollama serve` in a terminal).
   If you see `address already in use`, Ollama is already running.
2. From the project folder:

**macOS / Linux**

```bash
cd ~/TestCaseConversion
./run
```

**Windows**

```powershell
cd C:\path\to\TestCaseConversion
.\run.cmd
```

The Conversion Studio window should open. After setup, with the virtual
environment activated, you can also run `studio`.

### Suggested first convert

**Settings** → **Qwen3 4B** or **14B** → **Input** → Procedure sheet
**Impact Response**, rows **12–12** → **Convert**. Per-case timing appears in
the Run activity log as each case finishes.

### Troubleshooting

| Problem | Fix |
|---------|-----|
| `./run: command not found` / permission error | `chmod +x run`, then `./run` again |
| `python: command not found` | Use `./run` (it uses `.venv`), or activate `.venv` first |
| Window does not appear | Do not set `QT_QPA_PLATFORM=offscreen` (tests only) |
| Convert cannot connect | Start Ollama and ensure a model is pulled |
| Workbook missing | Add the required sample demo input/output files to the project folder |

---

## Recommended convert path

For a controlled run, convert a **single case**:

1. Settings → **Qwen3 4B** (faster) or **Qwen3 14B** (more reliable JSON) → Save.
2. Input → Procedure sheet **Impact Response** → rows **12–12** (one case).
3. Configure → Convert → Review → Export.
4. Optionally open the audit JSON under `Documents/HIL Exports/audit/`.

Avoid “Use all populated rows” unless you intentionally want a long batch.

Notes:

- Model calls stay on loopback Ollama (no cloud model endpoint).
- Sheet-scoped selection avoids selecting the same Excel row on every sheet.
- Export is blocked if Convert reported case failures.
- Review checks naming/format compliance, not procedure correctness.

---

## Modes

| Mode | How you get it | Behavior |
|------|----------------|----------|
| **BMS Mode** (default) | `./run` | Live workbook → Qwen → TC2 write |
| **Demo Mode** | Tests / `create_application(use_gold_workspace=False)` | Sample data; simulated export |

If the BMS workbook fails to load, the application stays in BMS Mode and blocks
Convert. It does not fall back to Demo Mode.

---

## UI map

Primary workflow (left rail):

| Step | Page | Purpose |
|------|------|---------|
| 1 | **Input** | Workbook preview and case selection |
| 2 | **Configure** | BMS readiness / naming options |
| 3 | **Convert** | Live Qwen run, progress, activity log |
| 4 | **Review** | Inspect proposed TC2 steps |
| 5 | **Export** | Write TC2 `.xlsx` |

Supporting pages: Dashboard, Libraries, AI & Knowledge (shell — not productized
RAG for BMS), Settings (theme, Ollama endpoint/model).

---

## Architecture

```
src/hil_test_case_converter/
  app.py                 # GUI entry (BMS Mode)
  core/                  # AppState, services, audit, logging, live worker
  pipeline/              # BMS reader, Qwen converter, repair, TC2 I/O
  domains/bms/           # functions.yaml, variables.yaml, prompts, rules
  domains/adas|charging/ # stubs (dev-only; not in shipping GUI)
  ui/                    # PySide6 shell + pages
```

**Data flow:** Excel → `NormalizedTestCase` → `QwenConverter` (Ollama JSON schema)
→ JSON salvage/retry if needed → `repair_steps` → Review/compliance →
`write_tc2_workbook` → audit JSON.

**Flags**

- GUI live path: `prefer_canonical_repair=False`
- CLI `pipeline/run.py` defaults the same; `--prefer-canonical-repair` is for evaluation only
- Live Convert HTTP timeout: **300s** per model call

---

## Models (local Ollama)

| UI label | Ollama tag | Notes |
|----------|------------|--------|
| Qwen3 4B | `qwen3:4b` | Faster · ~15–30s/case when warm |
| Qwen3 8B | `qwen3:8b` | Balanced quality / speed |
| Qwen3 14B Q4_K_M | `qwen3:14b` | Default / more reliable JSON · often ~1–2 min/case |
| Qwen3.6 27B | `qwen3.6:27b` | Not recommended for Convert |

Only loopback endpoints are allowed (`127.0.0.1` / `localhost`).
The model cannot be changed while Convert is running.

```bash
ollama pull qwen3:14b
ollama pull qwen3:4b
# optional:
ollama pull qwen3:8b
ollama pull qwen3.6:27b
```

Convert includes JSON salvage (markdown fences / embedded objects) and one
automatic retry when the model returns non-JSON.

---

## Workbooks & paths

You need the required test input and output files for this sample demo on your
machine (they are not shipped in the GitHub repository). Place them where the
application can find them (project folder or `workbooks/`).

Runtime outputs:

| Path | Contents |
|------|----------|
| `Documents/HIL Exports/` | TC2 exports |
| `Documents/HIL Exports/audit/` | Per-Convert JSON audit trail |
| `Documents/HIL Exports/logs/conversion-studio.log` | Application log |

---

## Selection details

BMS workbooks reuse the same Excel row numbers on every procedure sheet
(row 12 ≈ case 001 on Impact Response, SOC, SOH, and so on).

| Control | Meaning |
|---------|---------|
| **Procedure sheet** | Excel tab the row range applies to |
| **Start / End row** | Inclusive Excel rows **on that sheet only** |
| Impact Response · 12–12 | Exactly `TC_ImpactResponse_001` (1 case) |

---

## Accuracy & performance

- **4B:** ~15–30s/case when warm
- **14B:** often ~1–2 min/case
- Prefer small batches
- Full ~685-case runs are not practical in one session
- Review checks **naming/format compliance**, not procedure correctness
- Human review is required before releasing converted procedures
- Case failures block Export until Convert succeeds with zero failures
- Only **critical** naming findings block Export (plus Convert failures / missing steps)

Accepted BMS header aliases include: Test Case No., Requirement ID, Performance
Objective, Test Name Procedure, Acceptance Criteria.

---

## Packaging (Windows)

See [packaging/windows/PACKAGING.md](packaging/windows/PACKAGING.md).

```powershell
.\packaging\windows\build_windows.ps1 -Clean
```

The packaging kit targets version **1.0.0**. A clean-machine signed installer has
not been validated from the macOS development workspace. Customer distribution
requires signing, SmartScreen validation, legal review, and the UI parity
checklist in `PACKAGING.md`.

Windows UI requirements: bundled IBM Plex fonts, Documents paths via Windows
Known Folders, and validation at 100/125/150% display scaling.

---

## Tests

```bash
python -m pytest
# optional live Ollama:
pytest -m ollama
```

Headless Qt uses `QT_QPA_PLATFORM=offscreen` (set in `tests/conftest.py`).

---

## Known limitations

| Topic | Status |
|-------|--------|
| Arbitrary non-BMS workbooks | Not supported |
| ADAS / Charging domains | Stubs only; hidden from production GUI |
| Document RAG / indexing | UI shell; not productized for BMS |
| Multi-user auth / roles | Not implemented (local single-user desktop) |
| CI / GitHub Actions | Pytest CI present; Windows packaging is manual |
| Accuracy SLA | None — human Review required |
| Full-workbook convert | Not practical for operations |
| Legal (Qt, Ollama/Qwen, Inno) | Requires organizational legal review before redistribution |
| Code signing | Separate release process |

**Supported today:** supervised local conversion from source (or an internal
unsigned Windows build), small selected batches, local Ollama, human Review,
and TC2 export with audit trail.

**Not supported yet:** signed customer installer for unattended hand-off,
unattended full-workbook conversion, enterprise auth/fleet, or guaranteed
procedure correctness.

---

## Operational checklist

1. Start Ollama and pull an approved model (`qwen3:4b` and/or `qwen3:14b`).
2. Launch with the BMS workbook discoverable (`HIL_DATA_DIR` or project root).
3. Confirm the header shows **BMS MODE** (not Demo Mode).
4. Keep selection to one case (or a small range on one Procedure sheet).
5. Configure → Convert → Review → Export.
6. Confirm audit JSON under `Documents/HIL Exports/audit/` and logs under
   `Documents/HIL Exports/logs/`.

Stay on Input → Configure → Convert → Review → Export. Treat **AI & Knowledge**
as not productized for BMS in this release.

Workbook location is resolved from install/data paths (or `HIL_DATA_DIR`);
there is no in-app file picker for alternate workbooks in this release.

---

## Environment variables

| Variable | Purpose |
|----------|---------|
| `HIL_DATA_DIR` | Override root for workbook search |

---

## License / notices

See `LICENSES/` and `THIRD_PARTY_NOTICES.md`. Confirm Qt/PySide6, Ollama, and
model licenses with legal counsel before redistribution.

---

## Repository

- App entry: `./run` (or `studio` / `python -m hil_test_case_converter`)
- Package: `hil-test-case-converter` (`pyproject.toml`)
- Remote: `https://github.com/kalwad/PulseMo-TC-Converter.git`
