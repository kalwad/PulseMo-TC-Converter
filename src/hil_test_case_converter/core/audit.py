"""Production audit trail for live BMS conversions."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from hil_test_case_converter.core.user_paths import audit_dir as _audit_dir
from hil_test_case_converter.core.user_paths import documents_dir

logger = logging.getLogger(__name__)

# Display/default path; does not create directories at import time.
DEFAULT_AUDIT_DIR = documents_dir() / "HIL Exports" / "audit"


def new_conversion_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]


def audit_dir() -> Path:
    return _audit_dir()


def write_conversion_audit(
    *,
    conversion_id: str,
    model_id: str,
    workbook_path: str,
    summary: dict[str, Any],
    timings: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    total_seconds: float,
    export_path: str = "",
) -> Path:
    """Write a JSON audit record for supportability and traceability."""

    payload = {
        "conversion_id": conversion_id,
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "product": "Conversion Studio",
        "domain": "bms",
        "model_id": model_id,
        "workbook_path": workbook_path,
        "summary": summary,
        "timings": timings,
        "failures": failures,
        "failure_count": len(failures),
        "total_seconds": round(float(total_seconds), 3),
        "export_path": export_path,
        "prefer_canonical_repair": False,
    }
    path = audit_dir() / f"conversion-{conversion_id}.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info("Wrote conversion audit %s", path)
    return path
