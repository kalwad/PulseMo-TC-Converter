# Conversion Studio (Pulsemo)

Desktop app that converts customer **BMS Excel test procedures** into company
**TC2** layout using a **local Qwen model** via [Ollama](https://ollama.com/).

Brand: **Pulsemo** · Product: **Conversion Studio** · Version: `1.0.0`

**What 1.0.0 means:** BMS-only supervised local conversion is production-hardened
(audit trail, export gate on failures, file logs, no stub domains in the GUI).
It does **not** mean a signed Windows installer or unattended fleet deployment.

---

## What it does

1. Loads the company BMS workbook (`BMS_Test_Procedures_LB_6B_CR7.xlsx`)
2. Lets you select test cases across all procedure sheets (~685 cases / 11 sheets)
3. Runs **live local Qwen** on each selected case (one at a time)
4. Applies light deterministic repair (arity, aliases, waits, revert)
5. Lets you **Review** company-standard naming/compliance (not “gold accuracy”)
6. **Exports** a real TC2-layout `.xlsx` (+ optional `.compliance.json`)
7. Writes a **conversion audit JSON** under `Documents/HIL Exports/audit/`

It is **not** a universal “any company Excel” converter. Input must be
BMS-shaped (recognized headers). Output is the fixed TC2 / xIL step layout.

---

## Quick start (development)

Requires **Python 3.11** (not 3.12+).

```bash
python3.11 -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"

# Workbooks must be findable (repo root is enough in dev):
#   BMS_Test_Procedures_LB_6B_CR7.xlsx
#   TC2.xlsx
# Or set HIL_DATA_DIR to a folder that contains them (or workbooks/ under it).

ollama pull qwen3:4b               # recommended
ollama serve
python -m hil_test_case_converter
```

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
ollama pull qwen3:4b
python -m hil_test_case_converter
```

---

## Modes

| Mode | How you get it | Behavior |
|------|----------------|----------|
| **BMS Mode** (default app) | `python -m hil_test_case_converter` | Live workbook → Qwen → TC2 write |
| **Demo Mode** | Tests / `create_application(use_gold_workspace=False)` | Sample data; simulated export |

If the BMS workbook **fails to load**, the app stays in BMS Mode and **blocks
Convert** with an error. It does **not** silently fall back to Demo Mode.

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
→ `repair_steps` → Review/compliance → `write_tc2_workbook` → audit JSON.

**Important flags**

- GUI live path: `prefer_canonical_repair=False` (real model output + light repair)
- CLI `pipeline/run.py` defaults the same; pass `--prefer-canonical-repair` only
  for evaluation — do not treat CLI gold % as free-form Qwen quality

---

## Models (local Ollama only)

Approved profiles (Settings + AI & Knowledge share one mapping):

| UI label | Ollama tag | Notes |
|----------|------------|--------|
| Qwen3 4B | `qwen3:4b` | **Recommended** · ~15–30s/case when warm |
| Qwen3 8B | `qwen3:8b` | Higher quality · slower |
| Qwen3 14B Q4_K_M | `qwen3:14b` | Slower on small machines |
| Qwen3.6 27B | `qwen3.6:27b` | Not recommended for Convert · must `ollama pull` |

Only **loopback** endpoints are allowed (`127.0.0.1` / `localhost`).
Model cannot be changed while Convert is running.

```bash
ollama pull qwen3:4b
# optional:
ollama pull qwen3:8b
ollama pull qwen3:14b
ollama pull qwen3.6:27b
```

---

## Workbooks & paths

Required files:

- `BMS_Test_Procedures_LB_6B_CR7.xlsx` — customer procedures
- `TC2.xlsx` — **format sample** (layout reference), not gold answers per case

Search order (`HIL_DATA_DIR`, exe dir, repo root, `workbooks/`, `assets/workbooks/`).
Windows packaging copies both into `workbooks/` next to the executable.

Runtime outputs (created on use):

| Path | Contents |
|------|----------|
| `Documents/HIL Exports/` | TC2 exports |
| `Documents/HIL Exports/audit/` | Per-Convert JSON audit trail |
| `Documents/HIL Exports/logs/conversion-studio.log` | Rotating application log |

---

## Workflow (BMS Mode)

1. **Input** — select cases (default preselects 10 Impact Response cases; all sheets load)
2. **Configure** — BMS readiness / naming (domain is fixed to BMS)
3. **Convert** — live Qwen per case; cancel interrupts the Ollama stream
4. **Review** — company-standard compliance (functions/signals); Review locked until Convert finishes
5. **Export** — writes real TC2 `.xlsx`; **blocked if any case failed** during Convert

Secondary pages (Dashboard, Libraries, AI & Knowledge, Settings) support the
workflow; Libraries show the live BMS YAML function list in BMS Mode.

---

## Accuracy & performance (read this)

- **Target:** ~15–30 seconds per case on `qwen3:4b` after warm-up
- Soft request timeout: 45s; keep batches small on purpose
- **Converting all ~685 cases is not practical** in one run (hours of wall time)
- Review checks **naming/format compliance**, not “Qwen got the procedure right”
- **Human review is required** before releasing converted procedures
- Case failures finish with a **warning** toast and **block Export** until Convert
  succeeds with zero failures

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

**Ready today for:** supervised engineer use from source (or an internal unsigned
Windows build), small selected batches, local Ollama, human Review, real TC2
export with audit trail.

**Not ready for:** signed customer installer you can hand off and walk away,
unattended full-workbook conversion, enterprise auth/fleet, or guaranteed
procedure correctness.

---

## Supervised pilot checklist

Use this for engineer demos and internal reviews (not OEM handoff):

1. `ollama serve` and `ollama pull qwen3:4b` (or another approved profile)
2. Launch with the BMS workbook discoverable (`HIL_DATA_DIR` or repo root)
3. Confirm header badge shows **BMS MODE** (not Demo Mode)
4. Select a **small** case set (default preselect is fine) → Configure → Convert
5. Review company-standard findings → Export TC2 + optional compliance JSON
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
