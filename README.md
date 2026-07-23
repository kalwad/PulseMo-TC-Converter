# HIL Test Case Converter

HIL Test Case Converter is a polished, UI-first desktop prototype for reviewing
how customer test cases could be standardized into a TC1-style HIL workbook.
The application presents the complete workflow—Input, Configure, Convert,
Review, and Export—using realistic BMS demo data.

> **Demo Mode:** version 0.1.0 is an interactive design prototype. It does not
> read arbitrary customer workbooks, index documents, or write an output
> workbook. It can call a local `qwen3:14b` model through Ollama using only the
> prepared normalized sample rows.

## Highlights

- Nine customer-facing screens in a coherent desktop workflow
- Guided Input → Configure → Convert → Review → Export rail
- One clear owner for each decision: row selection lives on Input only
- Progressive disclosure keeps advanced engineering details out of the main path
- Title-only page and card hierarchy removes repetitive explanatory captions
- Contained, high-DPI-safe workflow rail for 100–150% display scaling
- Reopenable F1 product guide with plain-language terminology and scope
- Dark, light, and operating-system theme modes
- Excel-style source and review tables with a standard `QTableView` fallback
- Editable proposed steps, validation issues, evidence, and export gating
- Non-blocking local-Qwen analysis, conversion, cancellation, and restart
- Strict structured TC1 output plus deterministic post-generation checks
- Explicit sample-data and simulated-service disclosures throughout the UI
- Read-only approved `TC1.xlsx` demo template with the exact B5:B7,
  D7:J106, and O7:O16 output layout
- Windows 11 x64 standalone and Inno Setup packaging kit

## Technology

- Python 3.11
- PySide6 6.11.1
- PyQtDarkTheme 2.1.0
- QExtraWidgets 0.2.13
- QtAwesome 1.4.1
- pytest and pytest-qt

## Run from source

Python 3.11 is required; PyQtDarkTheme 2.1.0 does not support Python 3.12.

### Windows PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m hil_test_case_converter
```

## Enable the local Qwen agent

Install and start [Ollama](https://ollama.com/), then install the supported
14-billion-parameter model:

```bash
ollama pull qwen3:14b
ollama serve
```

The application checks `http://127.0.0.1:11434` when it opens. Use **AI &
Knowledge → Analyze prepared sample** for a direct test, or run the normal
conversion workflow. The endpoint and model can be changed under **Settings →
AI & paths**, but this build deliberately permits only loopback endpoints.

The model sees typed `SourceRow` records from the prepared fixture—not an
unknown workbook. Workbook-format discovery and customer-file ingestion remain
future `WorkbookService` work. For responsive demonstration runs, the current
agent uses up to eight selected normalized rows per request. Model confidence is
not measured accuracy; real accuracy needs representative inputs and
expert-approved expected outputs.

### macOS or Linux

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m hil_test_case_converter
```

Run the test suite with:

```bash
python -m pytest
```

## Core conversion pipeline (BMS → TC2)

The GUI remains a Phase-1 demo. The production conversion path is a CLI pipeline
that reads a customer BMS workbook, converts mapped cases with local Qwen
(Ollama), writes **TC2** layout (steps as columns), and scores against gold
`TC2.xlsx`.

```bash
# Deterministic path (no Ollama) — useful for verifying I/O + gold scoring
python scripts/run_pipeline.py --no-model

# Live local Qwen (default model: qwen3:14b; keep num_ctx modest on 24 GB Macs)
python scripts/run_pipeline.py --model qwen3:14b --context-size 4096

# Gold round-trip sanity check (must report 100%)
python scripts/run_pipeline.py --roundtrip-only
```

Gold mapping lives in [`assets/gold/manifest.json`](assets/gold/manifest.json).
Domain adapters follow the SRS layout under
[`src/hil_test_case_converter/domains/`](src/hil_test_case_converter/domains/)
(BMS implemented; Charging/ADAS placeholders).

## Explore the prototype

After launch, select **Guide** in the header or press **F1**. The guide explains
the five-step workflow, terms such as conversion readiness and TC1 output
layout, and which behaviors are interactive versus simulated.

The prepared sample workspace is safe to explore. It does not read a company
workbook, index documents, or create an Excel file. If local AI is available,
only the normalized prepared sample rows are sent to the loopback Ollama API.

For a concise stakeholder walkthrough, review scope, feedback checklist, and
curated screenshots, start with
[manager_review/START_HERE.md](manager_review/START_HERE.md).

See [UI_SPEC_REVIEW.md](UI_SPEC_REVIEW.md) for the current page-by-page SRS
coverage, TC1 mapping review, visual QA result, and production-phase boundaries.

The clean manager handoff is generated at
`deliverables/HIL_Test_Case_Converter_Manager_Review_0.1.0.zip`. Rebuild it
after changes with:

```bash
python scripts/build_manager_review_bundle.py
```

The ZIP contains the reviewed source, Windows build kit, notices, curated
screenshots, and Start Here guide. It is not a prebuilt Windows executable.

## Project layout

```text
assets/                    Application artwork, Qt resource map, demo template
LICENSES/                  Third-party license material
packaging/windows/         Windows build and installer kit
src/hil_test_case_converter/
tests/
THIRD_PARTY_NOTICES.md
```

## Windows package

The release workflow creates:

```text
dist/HILTestCaseConverter.dist/
dist/HIL_Test_Case_Converter_Setup_0.1.0.exe
```

Builds must run on a clean Windows 11 x64 environment with Python 3.11.
See [packaging/windows/PACKAGING.md](packaging/windows/PACKAGING.md) for
prerequisites, icon preparation, commands, validation, and release gates.

No Windows executable or installer is included in this source workspace.

## Licensing

This application uses Qt/PySide6 and other third-party software under their
respective licenses. Review [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
and [LICENSES/README.md](LICENSES/README.md) before distribution.

The Community Edition of Qt/PySide6 is offered under LGPLv3/GPLv3 terms, with a
commercial Qt license available separately. A proprietary installer using the
LGPL option must preserve users' relinking/replacement rights, license notices,
and the corresponding-source offer obligations that apply to the Qt libraries.
Company counsel should approve the final dependency inventory and distribution
method.
