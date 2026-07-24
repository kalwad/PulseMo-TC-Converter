# Gold evaluation pair (local files only)

Excel workbooks are **not** stored in git. Place them at the repository root
(or under `workbooks/` / `HIL_DATA_DIR`) on your machine:

| Artifact | Role |
|---|---|
| `../../BMS_Test_Procedures_LB_6B_CR7.xlsx` | Customer input workbook (local) |
| `../../TC2.xlsx` | Format / evaluation sample (local) |
| `manifest.json` | Maps Impact Response cases → blocks `TC1`–`TC10` (tracked) |

The sample workbook uses **TC2 layout**: each test case is a vertical block where
**steps are columns** and Function / Parameter 1–5 are rows. Do not score against
the older row-oriented `TC1.xlsx` template.
