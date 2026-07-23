# UI Demo Review Against SRS and TC1

Review date: 2026-07-20  
Prototype version: 0.1.0  
Review target: manager acceptance of the UI and local-agent Phase 1 demonstration

## Executive verdict

The application is ready to send for a guided manager review of the proposed
product experience. It covers the complete nine-screen structure and the
Input → Configure → Convert → Review → Export journey described in the SRS.
The interface consistently identifies sample data and simulated behavior, and
it mirrors the supplied TC1 output contract without claiming to parse unknown
company inputs or produce a real workbook. A working local `qwen3:14b` agent now
generates strict structured suggestions from up to eight normalized sample rows.

It is not a production converter yet. Real Excel discovery, document indexing,
production validation, output generation, authentication, and Windows installer
acceptance remain later-phase work.

## Page-by-page compliance

| SRS area | Demo status | Evidence in the prototype | Intentionally deferred |
|---|---|---|---|
| Dashboard | Complete for Phase 1 | BMS workspace, one clear next action, four essential KPIs, recent runs, issue counts | Live environment telemetry |
| Input File | Complete for Phase 1 | Clearly labeled synthetic workbook, concise file/sheet/row summary, all/range/highlighted-row selection, filterable preview | Arbitrary workbook browse, parsing, structure discovery, hidden-sheet handling |
| Configuration | Complete for Phase 1 | Read-only summary of the Input selection, BMS profile, TC1 template, report/log/MDF fields, concise readiness, collapsed advanced safeguards | Persisted customer profiles and production validation of configuration |
| Libraries | Complete for Phase 1 | Eight SRS functions, enable/clear controls, signal-group selection, search, presets, focused inspector with secondary definition details on demand | Approved company function/variable libraries and governed updates |
| AI & Knowledge | Complete for Phase 1 | Real loopback Ollama health check, Qwen3 14B load/unload, structured prepared-sample analysis, concise document list, and collapsed generation controls | Embeddings, vector index, real document ingestion, governed model installation |
| Conversion | Complete for Phase 1 | Concise readiness bar, non-blocking local-Qwen generation, cached-result reuse, cancel/restart, elapsed time, progress stages, deterministic post-generation checks, structured activity references | Real workbook extraction, retrieval, production rule set, and durable audit logging |
| Review | Complete for Phase 1 | Source context, editable Function/P1–P5 table, status filters, issue/evidence/candidate tabs, debounced revalidation, fixes, approval, reorder, export gating | Production scoring calibration, canonical-rule enforcement, multi-user approval |
| Export | Complete for Phase 1 | Output preview, three concise blockers, optional reports and TC1 mapping on demand, simulated success state | Workbook/report/audit file writes and operating-system file actions |
| Settings | Complete for Phase 1 | Focused appearance/reset screen, persisted loopback Ollama endpoint/model choice, planned paths, and licenses in separate tabs | Authentication, role gating, governed remote/service configuration |

## TC1 workbook contract checked

The supplied `TC1.xlsx` workbook was inspected directly. The demo reflects:

- report name, log name, and MDF type in `B5:B7`;
- step numbers 1–100 in `D7:D106`;
- function names in `E7:E106`;
- parameters P1–P5 in `F7:J106`;
- the protected function-list concept in `O7:O16`;
- preserved template behavior for the trailing `empty` rows in 107–108;
- sample BMS terms including `VCUPowerSupply`, `IgnitionStatus`,
  `CrashDetection`, `HVIL`, `LOI`, `PackVoltage`, `BusVoltage`, and
  `ContactorStatus`.

The prototype describes this as a fixed output layout, not as knowledge of the
unknown formats that future customer input workbooks may use.

## UX and visual QA completed

- Reviewed all nine pages at 1440×900 and 1280×720 in dark and light themes.
- Made Input the single owner of row selection; Configuration cannot override it.
- Removed repeated page banners, global status badges, duplicate actions, and
  redundant tables from the default view.
- Removed explanatory captions beneath page and card titles; retained necessary
  context through inline state, controls, accessible descriptions, tooltips, and
  the user-invoked Guide.
- Tightened the global workflow rail and verified that every step remains inside
  its container at 100%, 125%, and 150% display scaling.
- Added progressive disclosure for conversion safeguards, model controls,
  generation settings, function metadata, readiness details, optional reports,
  and the exact TC1 cell layout.
- Reduced Dashboard to four essential KPIs and one primary next action.
- Reduced Export findings to one readable line each while retaining full
  explanations in tooltips and Review.
- Replaced the Review source-row grid with the source context for the selected
  proposed step.
- Added automatic sidebar collapse at compact width.
- Removed 1280×720 clipping from Conversion and exposed Input row controls
  earlier.
- Kept Function and P1–P5 visible in the compact Review workspace and clarified
  the Issues, Evidence, and Candidates inspector.
- Improved light-theme semantic contrast and disabled-control readability.
- Added accessible names/descriptions for major tabs, fields, model settings,
  theme controls, tables, and workflow actions.
- Clearly separated the working local-Qwen path from simulated indexing,
  workbook reads, and file writes.
- Reconciled footer/workflow status after cancellation and issue resolution.
- Made library and signal selections affect conversion readiness.
- Made saved Configuration values flow into the TC1 B5:B7 Export preview.
- Required an actual correction for critical mappings; a critical finding
  cannot be dismissed unchanged.
- Kept the sample spreadsheet visible above the fold at both target sizes.
- Clarified that a prepared review proposal is loaded at startup.
- Kept exact function names and the Confidence column visible in Review.
- Verified the real Cocoa/QExtraWidgets table path, numeric row sorting, header
  filter controls, and high-DPI filter popup—not only the headless fallback.

## Validation result

- `pytest`: 36 passed
- `ruff`: passed
- Python compilation: passed
- Live acceptance: Ollama 0.31.2 found installed `qwen3:14b`; a two-row
  structured request returned the expected write/read-compare pairs in 33.31
  seconds after prompt hardening. The eight-row UI-sized path returned valid
  structured output in 65.09 seconds. The complete UI-button/background-signal
  path returned four suggestions from two selected rows in 38.03 seconds.
- dependency integrity (`pip check`): passed
- deployment-entry import smoke test: passed
- Screenshot matrix: 56 current page captures (dark/light target sizes plus
  125% and 150% scale checks), with the Guide and representative pages visually
  inspected for hierarchy, clipping, contrast, and density
- QExtraWidgets remains wrapped with the application-owned standard
  `QTableView` fallback for safer startup and headless testing.

## Manager handoff

- `manager_review/START_HERE.md` provides the recommended eight-minute
  walkthrough, decision checklist, scope boundary, and curated screenshots.
- `deliverables/HIL_Test_Case_Converter_Manager_Review_0.1.0.zip` is a clean,
  reproducible review bundle without the 1.3 GB development environment,
  caches, or raw QA captures.
- The Windows deployment entry now has a directly executable top-level launcher
  and a regression test.
- The review bundle is not a Windows installer. A standalone `.exe` must still
  be built and accepted on a clean Windows 11 x64 machine before independent
  customer distribution.

## Open inputs needed before production implementation

The SRS correctly leaves several business decisions unresolved. The company
still needs to supply or approve:

- representative customer input workbook variants;
- canonical BMS variable definitions, aliases, units, ranges, and permissions;
- exact contracts for all functions, including wait-unit behavior;
- approved reference documents and document precedence rules;
- multi-sheet, empty-row, overflow, and partial-conversion policies;
- validation thresholds and the benchmark/gold dataset used to measure actual
  conversion accuracy;
- audit, retention, access-control, and administrator requirements.

Until a gold-standard dataset exists, the percentages shown in Review are
explicitly demo mapping-confidence scores, not measured accuracy.
