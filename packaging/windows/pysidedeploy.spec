[app]

# Paths are resolved from the repository root by build_windows.ps1.
title = HILTestCaseConverter
project_dir = .
input_file = src/hil_test_case_converter_entry.py
exec_directory = dist
project_file =

# The build script sets this in a temporary copy when assets/app_icon.ico exists.
icon =

[python]

# pyside6-deploy replaces this with the active packaging interpreter.
python_path =
packages = Nuitka==4.0,ordered_set,zstandard

[qt]

qml_files =
excluded_qml_plugins = QtQuick,QtQuick3D,QtCharts,QtWebEngine,QtTest,QtSensors
modules = Core,Gui,Widgets,Svg
plugins = imageformats,platforms,styles

[nuitka]

mode = standalone
macos.permissions =
extra_args = --quiet --noinclude-qt-translations=True --windows-console-mode=disable --output-filename=HILTestCaseConverter.exe --windows-file-version=1.0.0.0 --windows-product-version=1.0.0.0 --windows-product-name=Conversion-Studio --windows-company-name=Pulsemo --windows-file-description=Conversion-Studio-by-Pulsemo --deployment --assume-yes-for-downloads --include-data-dir=assets=assets --include-data-dir=src/hil_test_case_converter/domains=hil_test_case_converter/domains --include-data-files=BMS_Test_Procedures_LB_6B_CR7.xlsx=workbooks/BMS_Test_Procedures_LB_6B_CR7.xlsx --include-data-files=TC2.xlsx=workbooks/TC2.xlsx --report=build/windows/nuitka-compilation-report.xml

[android]

wheel_pyside =
wheel_shiboken =
plugins =

[buildozer]

mode = debug
recipe_dir =
jars_dir =
ndk_path =
sdk_path =
modules =
local_libs =
arch =
