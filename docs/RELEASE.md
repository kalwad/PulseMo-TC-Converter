# Release checklist (Conversion Studio 1.0)

Operational guide for supervised local releases. This is not a customer-ship
sign-off until Authenticode and legal gates are complete.

## Runtime prerequisites

- **Python 3.11** (dev / source launch) or the Windows standalone from packaging
- **[Ollama](https://ollama.com/)** running locally with an approved model
  (`qwen3:4b` and/or `qwen3:14b`)
- Proprietary sample workbooks on the machine (not in git):
  - `BMS_Test_Procedures_LB_6B_CR7.xlsx`
  - `TC2.xlsx`
  - Or set `HIL_DATA_DIR` to a folder that contains them

## How to launch

| Path | Command | Notes |
|------|---------|--------|
| Source (macOS / Linux) | `./run` | BMS Mode by default |
| Source (Windows) | `.\run.cmd` | Same |
| Console script | `studio` | After `pip install -e .` |
| Windows installer | Start menu **Conversion Studio** | Build via `packaging/windows/` |

## Unsigned vs customer-ready

| Artifact | Status |
|----------|--------|
| Source `./run` / unsigned Inno installer | **Internal / smoke only** |
| Authenticode-signed installer + SmartScreen check | Required before external hand-off |
| Legal clearance (Qt/PySide6, Inno, model terms) | Required before redistribution |

Details and the Windows UI parity checklist live in
[`packaging/windows/PACKAGING.md`](../packaging/windows/PACKAGING.md).

## Smoke test (every candidate build)

1. Confirm header shows **BMS MODE** (not Demo Mode).
2. **Settings** → choose approved model → Save.
3. **Input** → Impact Response → rows **12–12**.
4. Configure → Convert → Review → Export.
5. Confirm under `Documents/HIL Exports/`:
   - TC2 workbook
   - `audit/` JSON
   - `logs/conversion-studio.log`

## CI vs packaging

- GitHub Actions runs `ruff check` and `pytest` on Ubuntu (no Windows build).
- Windows standalone builds are manual on a Windows 11 x64 machine/VM.
- Full workbook conversion and accuracy SLA are out of scope for this release.
