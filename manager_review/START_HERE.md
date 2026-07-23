# HIL Test Case Converter — Manager UI Review

Review build: 0.1.0  
Review date: 2026-07-20  
Decision requested: approve the proposed desktop experience and workflow for the next implementation phase.

> **Review scope — sample workflow with local AI**
>
> This build is ready for a guided product and design review. It uses a prepared
> synthetic BMS workbook. A local `qwen3:14b` model can generate TC1 suggestions
> from up to eight normalized sample rows through Ollama. It does **not** read a
> customer workbook, search company documents, measure real conversion accuracy,
> or create an Excel file.

## Recommended 8-minute walkthrough

1. **Dashboard** — confirm that the current workspace, readiness, issue counts,
   recent runs, and next action are understandable at a glance. Page and card
   headings intentionally use title-only hierarchy; explanations remain in
   tooltips and the Guide instead of repeating beneath every title.
2. Open **Guide** in the header (or press **F1**) — review the plain-language
   workflow, terminology, and prototype boundaries.
3. **Input File** — inspect the prepared `Customer_BMS_Validation.xlsx` sample,
   search the table, and switch between all rows, a range, and highlighted rows.
4. **Configuration** — confirm that the row choice from Input is carried
   forward, then review the TC1 report fields and concise readiness summary.
   Row selection intentionally exists on Input only; advanced safeguards are
   available through the collapsed **Advanced options** control.
5. **Libraries** and **AI & Knowledge** — inspect the proposed BMS functions,
   signals, and knowledge-document placeholders. Select **Check connection**,
   then **Analyze prepared sample** to exercise the real local model. The first
   request can take about a minute while the 9.3 GB model loads.
6. **Conversion** — select **Start sample conversion**, try **Cancel run**, then
   restart. If the same rows were already analyzed, the validated Qwen result is
   reused; otherwise generation runs in the background.
7. **Review** — compare source context with Function/P1–P5 output, inspect the
   Issues, Evidence, and Candidates tabs, and apply or approve the remaining
   review items. Critical findings must be corrected before export can unlock.
8. **Export** — resolve the three concise blockers, expand the TC1 layout only
   if needed, and run the export simulation. No workbook is written. Finish in
   **Settings** by switching theme.

## What to evaluate

- Is the Input → Configure → Convert → Review → Export flow obvious?
- Is it always clear which actions are simulated?
- Are the engineering terms understandable without training?
- Does the source-to-TC1 review screen provide enough trust and control?
- Are issue severity, mapping confidence, and export readiness easy to interpret?
- Is the default information density clear enough for a first-time user?
- Does the title-only hierarchy make each screen easier to scan?
- Does the five-step workflow rail remain visually contained and readable?
- Are advanced engineering details easy to find without overwhelming the main task?
- What company branding, terminology, or default settings should be added?

## What is intentionally not being approved yet

- support for unknown customer workbook layouts;
- arbitrary customer-workbook ingestion and Retrieval-Augmented Generation (RAG);
- company-approved BMS function and variable contracts;
- deterministic validation, real accuracy measurement, or a gold dataset;
- Excel/report/audit file generation;
- authentication, roles, retention, and security controls;
- a signed and clean-machine-validated Windows installer.

The percentages on Review are **demo mapping-confidence scores**, not measured
accuracy. Real accuracy can only be reported after representative input files
and expert-approved expected outputs are available.

## Suggested delivery

For this review, use a guided screen share from the prepared workspace or have a
technical reviewer run the source with Python 3.11. A Windows `.exe` is not
included in the macOS workspace; the checked-in Windows build kit still requires
compilation and clean-machine validation on Windows 11 x64.

## Representative screens

### Dashboard and product guide

![Dashboard](screenshots/01_dashboard.png)

![Product guide](screenshots/02_product_guide.png)

### Input and focused configuration

![Prepared sample input](screenshots/03_input.png)

![Focused configuration](screenshots/04_configuration.png)

### Conversion and quality review

![Conversion simulation](screenshots/05_conversion.png)

![Source-to-output review](screenshots/06_review.png)

### Export preview and light theme

![Export preview](screenshots/07_export.png)

![Light theme](screenshots/08_light_theme.png)

### Working local AI connection

![Local Qwen agent](screenshots/09_local_ai.png)

![Local AI settings](screenshots/10_ai_settings.png)

For the detailed SRS/TC1 coverage matrix and validation record, see
[`UI_SPEC_REVIEW.md`](../UI_SPEC_REVIEW.md).
