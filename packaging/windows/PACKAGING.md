# Windows packaging

This kit creates an installed, standalone Windows application. It deliberately
does not use Nuitka one-file mode.

## Outputs

```text
dist/HILTestCaseConverter.dist/
dist/HIL_Test_Case_Converter_Setup_0.1.0.exe
```

No executable has been built or validated in the macOS source workspace.

The build copies these runtime data files into the distributable:

- `workbooks/BMS_Test_Procedures_LB_6B_CR7.xlsx`
- `workbooks/TC2.xlsx`
- `hil_test_case_converter/domains/**` (YAML + prompts)

If the BMS workbook is missing at runtime, the app stays in BMS mode and blocks
Convert with an error — it does **not** silently fall back to Demo Mode.

## Prerequisites

- Clean Windows 11 x64 machine or VM
- 64-bit CPython 3.11 available through `py -3.11`
- PowerShell 5.1 or newer
- Microsoft C++ Build Tools with the x64 compiler and `dumpbin`
- Inno Setup 6.7, with `ISCC.exe` available on `PATH` or in its default folder
- Network access for the first dependency/compiler-tool download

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

From the repository root:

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
Python license, and invokes Inno Setup.

`packaging/windows/pysidedeploy.spec` is copied to `build/windows` before use
because `pyside6-deploy` updates its configuration. The checked-in file is not
modified.

## Release validation

Test the installer on a clean Windows 11 x64 standard-user account:

1. Confirm installation does not request administrator elevation.
2. Launch from the Start menu and optional desktop shortcut.
3. Exercise every page in dark, light, and System modes.
4. Verify QExtraWidgets filters and the standard-table fallback.
5. Run conversion cancellation/restart and both blocked and allowed export paths.
6. Confirm settings persist after restart.
7. Verify the application launches without Python installed.
8. Confirm `platforms/qwindows.dll`, notices, and license files are installed.
9. Uninstall and confirm the per-user application directory is removed.
10. Scan and sign the final installer under the company's release process.

## Distribution gates

- Replace demo-only version metadata if the release version changes.
- Regenerate when needed and visually inspect `assets/app_icon.ico`.
- Review the actual built distribution with `pip list`, Nuitka's compilation
  report, and a software-composition-analysis tool.
- Retain Qt/PySide6 LGPL relinking/replacement rights and provide the required
  notices and corresponding-source offer, or use an appropriate commercial Qt
  license.
- Obtain company legal approval for the final dependency inventory.
- Review Inno Setup's then-current commercial-use terms and purchase the
  requested license before customer distribution when applicable.
- Apply Authenticode signing and test SmartScreen reputation; signing is not
  performed by this script.
