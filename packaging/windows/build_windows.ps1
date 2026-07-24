[CmdletBinding()]
param(
    [switch]$Clean,
    [switch]$DryRun,
    [switch]$SkipTests,
    [switch]$SkipInstaller,
    [string]$PythonLauncher = "py",
    [string]$InnoCompiler = ""
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,

        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    Write-Host "> $FilePath $($Arguments -join ' ')" -ForegroundColor DarkGray
    & $FilePath @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $FilePath"
    }
}

function Resolve-InnoCompiler {
    param([string]$RequestedPath)

    if ($RequestedPath) {
        if (-not (Test-Path -LiteralPath $RequestedPath -PathType Leaf)) {
            throw "Inno Setup compiler was not found at '$RequestedPath'."
        }
        return (Resolve-Path -LiteralPath $RequestedPath).Path
    }

    $command = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    $candidates = @()
    if (${env:ProgramFiles(x86)}) {
        $candidates += Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"
    }
    if ($env:ProgramFiles) {
        $candidates += Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"
    }

    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return $candidate
        }
    }

    throw @"
Inno Setup 6.7 was not found. Install it and place ISCC.exe on PATH, pass
-InnoCompiler <path>, or use -SkipInstaller to build only the standalone folder.
"@
}

$isWindowsHost = [Environment]::OSVersion.Platform -eq [PlatformID]::Win32NT
if (-not $isWindowsHost) {
    throw "This build script must run on Windows 11 x64."
}
if (-not [Environment]::Is64BitOperatingSystem) {
    throw "A 64-bit Windows host is required."
}

$repoRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot "..\.."))
$entryPoint = Join-Path $repoRoot "src\hil_test_case_converter_entry.py"
$sourceSpec = Join-Path $PSScriptRoot "pysidedeploy.spec"
$installerScript = Join-Path $PSScriptRoot "HILTestCaseConverter.iss"
$buildRoot = Join-Path $repoRoot "build\windows"
$distRoot = Join-Path $repoRoot "dist"
$expectedDist = Join-Path $distRoot "HILTestCaseConverter.dist"
$expectedExe = Join-Path $expectedDist "HILTestCaseConverter.exe"
$expectedInstaller = Join-Path $distRoot "Conversion_Studio_Setup_1.0.0.exe"
$buildVenv = Join-Path $repoRoot ".venv-build"
$buildPython = Join-Path $buildVenv "Scripts\python.exe"

foreach ($requiredFile in @($entryPoint, $sourceSpec, $installerScript)) {
    if (-not (Test-Path -LiteralPath $requiredFile -PathType Leaf)) {
        throw "Required build input is missing: $requiredFile"
    }
}

$launcherCommand = Get-Command $PythonLauncher -ErrorAction SilentlyContinue
if (-not $launcherCommand) {
    throw "Python launcher '$PythonLauncher' was not found."
}
$launcherPath = $launcherCommand.Source
$launcherPrefix = @()
if ([IO.Path]::GetFileName($launcherPath) -ieq "py.exe") {
    $launcherPrefix = @("-3.11")
}

Push-Location $repoRoot
try {
    Invoke-Native $launcherPath ($launcherPrefix + @(
        "-c",
        "import struct,sys; assert sys.version_info[:2] == (3,11), sys.version; assert struct.calcsize('P') == 8, '64-bit Python required'; print(sys.version)"
    ))

    if ($Clean) {
        foreach ($generatedPath in @($buildRoot, $distRoot)) {
            if (Test-Path -LiteralPath $generatedPath) {
                Write-Host "Removing generated output: $generatedPath"
                Remove-Item -LiteralPath $generatedPath -Recurse -Force
            }
        }
    }

    if (-not (Test-Path -LiteralPath $buildPython -PathType Leaf)) {
        Write-Host "Creating isolated packaging environment at $buildVenv"
        Invoke-Native $launcherPath ($launcherPrefix + @("-m", "venv", $buildVenv))
    }

    Invoke-Native $buildPython @("-m", "pip", "install", "--upgrade", "pip")
    Invoke-Native $buildPython @("-m", "pip", "install", "-e", ".[dev,packaging]")

    # PySide6 6.11.1's deployment configuration is validated with Nuitka 4.0.
    Invoke-Native $buildPython @(
        "-m", "pip", "install",
        "Nuitka==4.0", "ordered-set>=4.1,<5", "zstandard>=0.23,<1"
    )

    Invoke-Native $buildPython @(
        "-c",
        "import PySide6, qdarktheme, qextrawidgets, qtawesome; assert PySide6.__version__ == '6.11.1'; print('Packaging dependencies verified')"
    )

    if (-not $SkipTests) {
        Invoke-Native $buildPython @("-m", "pytest")
    }

    New-Item -ItemType Directory -Path $buildRoot -Force | Out-Null
    New-Item -ItemType Directory -Path $distRoot -Force | Out-Null

    $runtimeSpec = Join-Path $buildRoot "pysidedeploy.spec"
    $specContent = [IO.File]::ReadAllText($sourceSpec)
    $specContent = [regex]::Replace(
        $specContent,
        "(?m)^project_dir\s*=.*$",
        "project_dir = $repoRoot"
    )
    $specContent = [regex]::Replace(
        $specContent,
        "(?m)^input_file\s*=.*$",
        "input_file = $entryPoint"
    )
    $specContent = [regex]::Replace(
        $specContent,
        "(?m)^exec_directory\s*=.*$",
        "exec_directory = $distRoot"
    )
    $specContent = [regex]::Replace(
        $specContent,
        "(?m)^python_path\s*=.*$",
        "python_path = $buildPython"
    )

    $icoPath = Join-Path $repoRoot "assets\app_icon.ico"
    if (Test-Path -LiteralPath $icoPath -PathType Leaf) {
        $specContent = [regex]::Replace(
            $specContent,
            "(?m)^icon\s*=.*$",
            "icon = $icoPath"
        )
    }
    else {
        Write-Warning @"
assets\app_icon.ico is missing. The build will use the deployment tool's
default icon. Generate the multi-resolution ICO before a customer release.
"@
    }

    $utf8WithoutBom = New-Object Text.UTF8Encoding($false)
    [IO.File]::WriteAllText($runtimeSpec, $specContent, $utf8WithoutBom)

    $deployTool = Join-Path $buildVenv "Scripts\pyside6-deploy.exe"
    if (-not (Test-Path -LiteralPath $deployTool -PathType Leaf)) {
        throw "pyside6-deploy.exe was not installed in the packaging environment."
    }

    $deployArgs = @("--config-file", $runtimeSpec, "--force")
    if ($DryRun) {
        $deployArgs += "--dry-run"
    }
    Invoke-Native $deployTool $deployArgs

    if ($DryRun) {
        Write-Host "Dry run complete. No executable or installer was produced." -ForegroundColor Green
        return
    }

    if (-not (Test-Path -LiteralPath $expectedDist -PathType Container)) {
        $standaloneCandidates = @(
            Get-ChildItem -LiteralPath $distRoot -Directory -Filter "*.dist"
        )
        if ($standaloneCandidates.Count -ne 1) {
            throw "Could not identify a single Nuitka standalone directory under '$distRoot'."
        }
        Move-Item -LiteralPath $standaloneCandidates[0].FullName -Destination $expectedDist
    }

    if (-not (Test-Path -LiteralPath $expectedExe -PathType Leaf)) {
        $exeCandidates = @(
            Get-ChildItem -LiteralPath $expectedDist -File -Filter "*.exe"
        )
        if ($exeCandidates.Count -ne 1) {
            throw "Could not identify the application executable in '$expectedDist'."
        }
        Rename-Item -LiteralPath $exeCandidates[0].FullName -NewName "HILTestCaseConverter.exe"
    }

    $licenseDestination = Join-Path $expectedDist "LICENSES"
    New-Item -ItemType Directory -Path $licenseDestination -Force | Out-Null
    Copy-Item -Path (Join-Path $repoRoot "LICENSES\*") `
        -Destination $licenseDestination -Recurse -Force
    Copy-Item -LiteralPath (Join-Path $repoRoot "README.md") `
        -Destination $expectedDist -Force
    Copy-Item -LiteralPath (Join-Path $repoRoot "THIRD_PARTY_NOTICES.md") `
        -Destination $expectedDist -Force

    # Company workbooks are local-only (not in git). They must already exist on
    # the build machine at repo root so they can ship next to the executable.
    $workbookDestination = Join-Path $expectedDist "workbooks"
    New-Item -ItemType Directory -Path $workbookDestination -Force | Out-Null
    foreach ($workbookName in @(
            "BMS_Test_Procedures_LB_6B_CR7.xlsx",
            "TC2.xlsx"
        )) {
        $workbookSource = Join-Path $repoRoot $workbookName
        if (-not (Test-Path -LiteralPath $workbookSource -PathType Leaf)) {
            throw "Required local workbook missing from repository root (not shipped in git): $workbookName"
        }
        Copy-Item -LiteralPath $workbookSource `
            -Destination (Join-Path $workbookDestination $workbookName) -Force
    }

    $domainSource = Join-Path $repoRoot "src\hil_test_case_converter\domains"
    $domainDestination = Join-Path $expectedDist "hil_test_case_converter\domains"
    if (-not (Test-Path -LiteralPath $domainSource -PathType Container)) {
        throw "Domain package directory missing: $domainSource"
    }
    New-Item -ItemType Directory -Path $domainDestination -Force | Out-Null
    Copy-Item -Path (Join-Path $domainSource "*") `
        -Destination $domainDestination -Recurse -Force

    $fontProbe = Join-Path $expectedDist "assets\fonts\IBMPlexSans-Regular.otf"
    if (-not (Test-Path -LiteralPath $fontProbe -PathType Leaf)) {
        throw "Bundled IBM Plex font missing from distributable: $fontProbe"
    }
    $logoProbe = Join-Path $expectedDist "assets\pulsemo_logo.png"
    if (-not (Test-Path -LiteralPath $logoProbe -PathType Leaf)) {
        throw "Pulsemo logo missing from distributable: $logoProbe"
    }
    $platformPlugin = Join-Path $expectedDist "PySide6\plugins\platforms\qwindows.dll"
    if (-not (Test-Path -LiteralPath $platformPlugin -PathType Leaf)) {
        # Nuitka may flatten plugin layout; also accept common alternate.
        $altPlugin = Get-ChildItem -LiteralPath $expectedDist -Recurse -Filter "qwindows.dll" -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if (-not $altPlugin) {
            throw "Qt Windows platform plugin qwindows.dll was not found in '$expectedDist'."
        }
    }

    $pythonBase = (& $buildPython -c "import sys; print(sys.base_prefix)").Trim()
    $pythonLicenseCandidates = @(
        (Join-Path $pythonBase "LICENSE.txt"),
        (Join-Path $pythonBase "LICENSE")
    )
    $pythonLicense = $pythonLicenseCandidates |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
    if ($pythonLicense) {
        Copy-Item -LiteralPath $pythonLicense `
            -Destination (Join-Path $licenseDestination "Python-runtime.txt") -Force
    }
    else {
        Write-Warning "The installed Python runtime license file was not found; add it before release."
    }

    $licenseCollector = @'
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path
import shutil
import sys

destination = Path(sys.argv[1]) / "installed-package-licenses"
packages = (
    "PySide6",
    "PySide6-Essentials",
    "PySide6-Addons",
    "shiboken6",
    "pyqtdarktheme",
    "QExtraWidgets",
    "QtAwesome",
    "darkdetect",
    "Nuitka",
    "ordered-set",
    "zstandard",
)

for package in packages:
    try:
        dist = distribution(package)
    except PackageNotFoundError:
        continue
    copied = 0
    package_dir = destination / f"{dist.metadata['Name']}-{dist.version}"
    for entry in dist.files or ():
        normalized = str(entry).replace("\\", "/")
        name = Path(normalized).name.lower()
        is_license = (
            "/licenses/" in f"/{normalized.lower()}/"
            or name.startswith(("license", "copying", "notice"))
        )
        if not is_license:
            continue
        source = Path(dist.locate_file(entry))
        if not source.is_file():
            continue
        relative = Path(*Path(normalized).parts[-3:])
        target = package_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        copied += 1
    if copied == 0:
        package_dir.mkdir(parents=True, exist_ok=True)
        (package_dir / "NO_EMBEDDED_LICENSE_FILE.txt").write_text(
            "No license file was exposed through installed distribution metadata.\n"
            "Review this package manually before release.\n",
            encoding="utf-8",
        )
'@
    Invoke-Native $buildPython @("-c", $licenseCollector, $licenseDestination)

    & $buildPython -m pip freeze |
        Out-File -LiteralPath (Join-Path $expectedDist "dependency-versions.txt") `
            -Encoding utf8
    if ($LASTEXITCODE -ne 0) {
        throw "Unable to create dependency-versions.txt."
    }

    $qtPlatformPlugin = Get-ChildItem -LiteralPath $expectedDist -Recurse `
        -File -Filter "qwindows.dll" | Select-Object -First 1
    if (-not $qtPlatformPlugin) {
        throw "The required Qt Windows platform plugin qwindows.dll was not bundled."
    }

    if (-not $SkipInstaller) {
        $iscc = Resolve-InnoCompiler $InnoCompiler
        Invoke-Native $iscc @($installerScript)
        if (-not (Test-Path -LiteralPath $expectedInstaller -PathType Leaf)) {
            throw "Inno Setup completed but the expected installer was not found."
        }
    }

    Write-Host ""
    Write-Host "Windows packaging completed." -ForegroundColor Green
    Write-Host "Standalone: $expectedDist"
    if (-not $SkipInstaller) {
        Write-Host "Installer:  $expectedInstaller"
    }
    Write-Host "The outputs are unsigned; complete the release checks in PACKAGING.md."
}
finally {
    Pop-Location
}
