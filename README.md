# Conversion Studio (Pulsemo)

Desktop app that converts customer **BMS Excel test procedures** into company
**TC2** layout using a **local Qwen model** via [Ollama](https://ollama.com/).

Brand: **Pulsemo** · Product: **Conversion Studio** · Version: `0.1.0`

---

## What it does

1. Loads the company BMS workbook (`BMS_Test_Procedures_LB_6B_CR7.xlsx`)
2. Lets you select test cases across all procedure sheets (~685 cases / 11 sheets)
3. Runs **live local Qwen** on each selected case (one at a time)
4. Applies light deterministic repair (arity, aliases, waits, revert)
5. Lets you **Review** company-standard naming/compliance (not “gold accuracy”)
6. **Exports** a real TC2-layout `.xlsx` (+ optional `.compliance.json`)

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
  core/                  # AppState, services, live conversion worker, paths
  pipeline/              # BMS reader, Qwen converter, repair, TC2 I/O
  domains/bms/           # functions.yaml, variables.yaml, prompts, rules
  domains/adas|charging/ # stubs (not implemented)
  ui/                    # PySide6 shell + pages
```

**Data flow:** Excel → `NormalizedTestCase` → `QwenConverter` (Ollama JSON schema)
→ `repair_steps` → Review/compliance → `write_tc2_workbook`.

**Important flags**

- GUI live path: `prefer_canonical_repair=False` (real model output + light repair)
- CLI `pipeline/run.py` historically used canonical repair for gold scoring — do
  not treat CLI gold % as free-form Qwen quality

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

---

## Workflow (BMS Mode)

1. **Input** — select cases (default preselects 10 Impact Response cases; all sheets load)
2. **Configure** — readiness / naming
3. **Convert** — live Qwen per case; cancel interrupts the Ollama stream
4. **Review** — company-standard compliance (functions/signals); Review locked until Convert finishes
5. **Export** — writes real TC2 `.xlsx`; optional `.compliance.json` sidecar

Secondary pages (Dashboard, Libraries, AI & Knowledge, Settings) support the
workflow; Libraries show the live BMS YAML function list in BMS Mode.

---

## Accuracy & performance (read this)

- **Target:** ~15–30 seconds per case on `qwen3:4b` after warm-up
- Soft request timeout: 45s; keep batches small on purpose
- **Converting all ~685 cases is not practical** in one run (hours of wall time)
- Review checks **naming/format compliance**, not “Qwen got the procedure right”
- **Human review is required** before releasing converted procedures
- Partial case failures finish with a **warning** toast (not a silent “all good”)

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

**Status:** packaging kit exists; a clean-machine signed installer has **not**
been validated in this macOS workspace. Treat shipping as a separate Windows
release task (signing, SmartScreen, legal).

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
| ADAS / Charging domains | Stubs only |
| Document RAG / indexing | UI shell; not productized for BMS |
| Support diagnostic log bundle | Settings checkbox not wired |
| CI / GitHub Actions | Not present |
| Accuracy SLA | None — human Review required |
| Full-workbook convert | Too slow for production ops |
| Legal (Qt LGPL/commercial, Ollama/Qwen, Inno) | Needs org legal review before customer ship |
| Code signing | Out of band |

**Ready today for:** supervised engineer pilot from source, small selected
batches, local Ollama, human Review, real TC2 export.

**Not ready for:** unsigned “hand to customer and walk away” product, unattended
full-workbook conversion, or guaranteed procedure correctness.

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
