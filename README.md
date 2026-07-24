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

After the one-time prerequisites below, day-to-day launch is just:

```bash
./run          # macOS / Linux
.\run.cmd      # Windows
```

`./run` creates `.venv` and installs the app on first launch if needed.

### Prerequisites (once per machine)

1. **Python 3.11** on your PATH (`python3.11` / `py -3.11`).
2. **[Ollama](https://ollama.com/)** installed and running.

**Install Ollama**

macOS / Linux:

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Windows (PowerShell):

```powershell
irm https://ollama.com/install.ps1 | iex
```

You can also download the desktop installer from [ollama.com/download](https://ollama.com/download).

**Pull models** offered in **Settings → Local AI** (skip ones you will not use):

```bash
ollama pull qwen3:4b
ollama pull qwen3:8b
ollama pull qwen3:14b
ollama pull qwen3.6:27b
```

| Settings label | Ollama tag | Notes |
|----------------|------------|--------|
| Qwen3 4B | `qwen3:4b` | Faster · ~15–30s/case when warm |
| Qwen3 8B | `qwen3:8b` | Balanced quality / speed |
| Qwen3 14B Q4_K_M | `qwen3:14b` | More reliable JSON · slower |
| Qwen3.6 27B | `qwen3.6:27b` | Available in UI · not recommended for Convert |

3. The required **BMS + TC2 sample workbooks** in the project folder (not in git).

### Optional: developers / tests

For pytest and lint tools, install the dev extras once:

```bash
./run   # ensures .venv exists
.venv/bin/python -m pip install -e ".[dev]"   # macOS / Linux
# or:  .venv\Scripts\python.exe -m pip install -e ".[dev]"   # Windows
```

### Launch

1. Ensure **Ollama is running** (Ollama app, or `ollama serve`).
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

The Conversion Studio window should open. With `.venv` active you can also run `studio`.

### Suggested first convert

**Settings → Local AI** → choose **Qwen3 4B** or **14B** → **Save and check**
(badge should show **Ready**) → **Input** → Procedure sheet **Impact Response**,
rows **12–12** → **Convert**. Per-case timing appears in the Run activity log as
each case finishes.

### Troubleshooting

| Problem | Fix |
|---------|-----|
| `./run: command not found` / permission error | `chmod +x run`, then `./run` again |
| First launch asks for Python 3.11 | Install Python 3.11, then `./run` again (it builds `.venv`) |
| Window does not appear | Do not set `QT_QPA_PLATFORM=offscreen` (tests only) |
| Convert cannot connect | Start Ollama and ensure a model is pulled |
| Workbook missing | Add the required sample demo input/output files to the project folder |

---

## Recommended convert path

For a controlled run, convert a **single case**:

1. Settings → Local AI → **Qwen3 4B** (faster) or **Qwen3 14B** (more reliable JSON) → **Save and check** (badge shows Ready).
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
| **Demo Mode** | Tests / `create_application(use_bms_workspace=False)` | Sample data; simulated export |

Optional: set `HIL_ENABLE_AI_RAG=1` (or pass `include_ai_rag=True`) to show the
experimental **AI & Knowledge** page. Shipping defaults hide it; model endpoint
and profile live under **Settings**.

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

Supporting pages: Dashboard, Libraries, Settings (theme, Ollama endpoint/model).
The experimental **AI & Knowledge** page is hidden in the shipping shell (opt-in
via `HIL_ENABLE_AI_RAG=1`); it is not productized RAG for BMS.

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
ollama pull qwen3:4b
ollama pull qwen3:8b
ollama pull qwen3:14b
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

See [packaging/windows/PACKAGING.md](packaging/windows/PACKAGING.md) and the
ops checklist in [docs/RELEASE.md](docs/RELEASE.md).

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

1. Start Ollama and pull the models you will use from Settings (see Prerequisites).
2. Launch with the BMS workbook discoverable (`HIL_DATA_DIR` or project root).
3. Confirm the header shows **BMS MODE** (not Demo Mode).
4. Keep selection to one case (or a small range on one Procedure sheet).
5. Configure → Convert → Review → Export.
6. Confirm audit JSON under `Documents/HIL Exports/audit/` and logs under
   `Documents/HIL Exports/logs/`.

Stay on Input → Configure → Convert → Review → Export. Model connection and
profile are configured under **Settings**.

Workbook location is resolved from install/data paths (or `HIL_DATA_DIR`);
there is no in-app file picker for alternate workbooks in this release.

---

## Environment variables

| Variable | Purpose |
|----------|---------|
| `HIL_DATA_DIR` | Override root for workbook search |
| `HIL_ENABLE_AI_RAG` | Show experimental AI & Knowledge page (`1`/`true`/`yes`/`on`) |

---

## License / notices

See `LICENSES/` and `THIRD_PARTY_NOTICES.md`. Confirm Qt/PySide6, Ollama, and
model licenses with legal counsel before redistribution.

---

## Repository

- App entry: `./run` (or `studio` / `python -m hil_test_case_converter`)
- Package: `hil-test-case-converter` (`pyproject.toml`)
- Remote: `https://github.com/kalwad/PulseMo-TC-Converter.git`
