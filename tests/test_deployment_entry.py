from __future__ import annotations

import runpy
from pathlib import Path


def test_deployment_entry_imports_outside_package_context() -> None:
    entry_point = Path(__file__).parents[1] / "src" / "hil_test_case_converter_entry.py"

    namespace = runpy.run_path(str(entry_point), run_name="deployment_smoke_test")

    assert callable(namespace["main"])
