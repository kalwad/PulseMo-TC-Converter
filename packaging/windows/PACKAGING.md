# Windows packaging

This kit creates an installed, standalone Windows 11 application for
**Conversion Studio** by Pulsemo (product version **1.0.0**). It deliberately
does not use Nuitka one-file mode (so `assets/fonts` and workbooks remain real
files beside the exe).

## Outputs

```text
dist/HILTestCaseConverter.dist/
dist/Conversion_Studio_Setup_1.0.0.exe
```

No executable has been built or validated in the macOS source workspace — run
this kit on a Windows 11 x64 machine before any customer hand-off.

**Unsigned by default.** Treat the installer as an internal/smoke artifact until
Authenticode signing + SmartScreen checks are complete (see [Release sequence](#release-sequence-clean-windows-11-vm)).

The build copies these runtime data files into the distributable:

- `assets/**` including IBM Plex fonts and logos (required for Windows UI parity)
- `workbooks/BMS_Test_Procedures_LB_6B_CR7.xlsx`
- `workbooks/TC2.xlsx`
- `hil_test_case_converter/domains/**` (YAML + prompts)

The build **fails** if IBM Plex fonts, the Pulsemo logo, or `qwindows.dll` are
missing from the standalone folder.

If the BMS workbook is missing at runtime, the app stays in BMS mode and blocks
Convert with an error — it does **not** silently fall back to Demo Mode.

## Local-only workbooks (not in git)

Customer Excel inputs and the TC2 format sample are **proprietary and gitignored**.
They are not present after a normal `git clone`.

Before building, place both files at the **repository root** on the build machine:

- `BMS_Test_Procedures_LB_6B_CR7.xlsx`
- `TC2.xlsx`

`build_windows.ps1` copies them into `workbooks/` next to the executable. The
script fails if either file is missing.

Alternatively set `HIL_DATA_DIR` at runtime to a folder that contains those files
(or a `workbooks/` subfolder).

## Prerequisites

- Clean Windows 11 x64 machine or VM
- 64-bit CPython 3.11 available through `py -3.11`
- PowerShell 5.1 or newer
- Microsoft C++ Build Tools with the x64 compiler and `dumpbin`
- Inno Setup 6.7, with `ISCC.exe` available on `PATH` or in its default folder
- Network access for the first dependency/compiler-tool download
- Local Ollama + an approved Qwen model on the test machine (runtime dependency)
- **Local copies** of the BMS + TC2 workbooks at repo root (see above)
- Code-signing certificate (Authenticode) for any external / customer distribution

Run the build from an **x64 Native Tools Command Prompt for VS** when possible,
then invoke PowerShell from that prompt. This ensures `dumpbin` and the compiler
are discoverable.

## Prepare the Windows icon

The repository contains the vector master at `assets/app_icon.svg` and a
multi-resolution `assets/app_icon.ico` containing 16, 24, 32, 48, 64, 128,
and 256 pixel layers. Keep the SVG as the source of truth and regenerate the
ICO after any artwork change.

One reproducible option with ImageMagick is:

```powershell
magick -background none assets/app_icon.svg `
  -define icon:auto-resize=256,128,64,48,32,24,16 assets/app_icon.ico
```

Inspect every size in Windows Explorer. The build can proceed without the ICO,
but it will warn and use deployment-tool defaults; that result is not a
customer-release candidate.

## Build

From the repository root (with workbooks already present):

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\packaging\windows\build_windows.ps1 -Clean
```

Useful variants:

```powershell
# Show the generated Nuitka command without compiling.
.\packaging\windows\build_windows.ps1 -DryRun

# Build the standalone folder but do not compile the installer.
.\packaging\windows\build_windows.ps1 -SkipInstaller

# Reuse an existing environment and omit the tests.
.\packaging\windows\build_windows.ps1 -SkipTests
```

The script creates `.venv-build`, installs the project with the `dev` and
`packaging` extras, runs tests, deploys through `pyside6-deploy` in standalone
mode, normalizes the output directory, copies the notices and exact installed
Python license, verifies fonts/logo/platform plugin, and invokes Inno Setup.

`packaging/windows/pysidedeploy.spec` is copied to `build/windows` before use
because `pyside6-deploy` updates its configuration. The checked-in file is not
modified.

## Release sequence (clean Windows 11 VM)

1. Clone the private repo; copy BMS + TC2 workbooks to the repository root.
2. Install build prerequisites (Python 3.11, VS Build Tools, Inno Setup 6.7).
3. Run `.\packaging\windows\build_windows.ps1 -Clean`.
4. Record **SHA256** of the installer and note the dist folder path:

```powershell
Get-FileHash dist\Conversion_Studio_Setup_1.0.0.exe -Algorithm SHA256
Get-ChildItem dist\HILTestCaseConverter.dist | Select-Object Name, Length
```

Retain the hash with the release notes for the internal build record.
5. Install the **unsigned** `Conversion_Studio_Setup_1.0.0.exe` as a standard user.
   Treat this install as **internal / smoke only** until Authenticode + legal
   gates below are complete.
6. Smoke test (unsigned):
   - Launch from Start menu (same outcome as source `./run` / `.\run.cmd`).
   - Confirm header **BMS MODE**.
   - Settings → model → Input Impact Response **12–12** → Convert → Review → Export.
   - Confirm files under `Documents\HIL Exports\` (workbook, audit JSON,
     `logs\conversion-studio.log`).
7. Complete the [Windows UI parity checklist](#windows-ui-parity-checklist-non-negotiable)
   at 100% / 125% / 150% scaling.
8. Sign the installer (and ideally the `.exe`) with **Authenticode**.
9. Re-install the signed build; verify SmartScreen / reputation behavior on a
   second clean machine when possible.
10. Only then treat the build as a customer / OEM candidate (pending legal
    approval of Qt/Inno/model terms — see Distribution gates).

## Windows UI parity checklist (non-negotiable)

Validate on a clean Windows 11 x64 standard-user account at **100%, 125%, and
150%** display scaling, in **dark / light / system** themes:

1. Installer does not require administrator elevation.
2. Launch from Start menu **and** Explorer (working directory may differ).
3. Confirm typography is **IBM Plex Sans** (not a sudden Segoe-only look). Settings
   → About should list IBM Plex; logs should not warn about missing fonts.
4. Sidebar brand, tables, badges, and metric numbers look dense and aligned —
   no clipped QExtraWidgets filter buttons.
5. Window fits a 1366×768 laptop at 125% (minimum size is 1024×640 logical).
6. Dark theme: title bar follows immersive dark mode on Windows 11.
7. Convert → Review → Export writes under the real Documents folder (including
   OneDrive-redirected Documents when present).
8. Audit JSON + `conversion-studio.log` appear under `Documents\HIL Exports\`.
9. Uninstall removes the per-user application directory.
10. Sign the installer (Authenticode) before any external distribution.

## Distribution gates

- **Internal distribution only** until Authenticode signing and legal approval
  are complete. An unsigned installer is a smoke artifact, not a customer release.
- Product/file versions must stay aligned at **1.0.0** (app, Inno, Nuitka metadata).
- Regenerate and visually inspect `assets/app_icon.ico`.
- Review the actual built distribution with `pip list`, Nuitka's compilation
  report, and a software-composition-analysis tool.
- Retain Qt/PySide6 LGPL relinking/replacement rights and provide the required
  notices and corresponding-source offer, or use an appropriate commercial Qt
  license.
- Obtain company legal approval for the final dependency inventory (including
  bundled IBM Plex OFL fonts).
- Review Inno Setup's then-current commercial-use terms and purchase the
  requested license before customer distribution when applicable.
- Apply Authenticode signing and test SmartScreen reputation; signing is not
  performed by this script.
- Confirm local-only workbooks were supplied on the build machine and shipped
  only inside the private distributable (never committed to git).
