"""Local Ollama client and non-blocking Qt model service.

The service accepts already-normalized :class:`SourceRow` records. Discovering
arbitrary customer workbook layouts remains a separate workbook-service concern.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from typing import Any
from urllib.parse import urlparse

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from .domain import (
    AgentRunResult,
    ApprovalStatus,
    LibraryDefinition,
    ModelStatus,
    ProposedStep,
    SourceRow,
    ValidationSeverity,
)
from .model_profiles import (
    DISPLAY_NAME_BY_MODEL_ID,
    MODEL_ID_BY_DISPLAY_NAME,
    model_is_installed,
    resolve_model_id,
)

JsonObject = dict[str, Any]
Transport = Callable[[str, str, JsonObject | None, float], Mapping[str, Any]]


class OllamaClientError(RuntimeError):
    """Raised when the local Ollama API cannot complete a safe request."""


def _loopback_endpoint(endpoint: str) -> str:
    normalized = str(endpoint).strip().rstrip("/")
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Enter a complete HTTP endpoint, such as http://127.0.0.1:11434")
    if parsed.hostname.lower() not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Only a local Ollama endpoint is allowed in this build")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("The Ollama endpoint must not contain a path, query, or fragment")
    return normalized


def _http_transport(
    method: str,
    url: str,
    payload: JsonObject | None,
    timeout: float,
) -> Mapping[str, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(8 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        detail = exc.read(4096).decode("utf-8", errors="replace").strip()
        raise OllamaClientError(
            f"Ollama returned HTTP {exc.code}"
            + (f": {detail}" if detail else "")
        ) from exc
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise OllamaClientError(f"Cannot reach local Ollama: {reason}") from exc

    if not raw:
        return {}
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise OllamaClientError("Ollama returned a response that was not valid JSON") from exc
    if not isinstance(decoded, Mapping):
        raise OllamaClientError("Ollama returned an unexpected response shape")
    return decoded


class OllamaClient:
    """Small synchronous Ollama REST client intended to run in a worker thread."""

    DEFAULT_ENDPOINT = "http://127.0.0.1:11434"
    DEFAULT_MODEL_ID = "qwen3:14b"
    MAX_SAMPLE_ROWS = 8

    def __init__(
        self,
        endpoint: str = DEFAULT_ENDPOINT,
        model_id: str = DEFAULT_MODEL_ID,
        *,
        transport: Transport | None = None,
        request_timeout: float = 300.0,
    ) -> None:
        self.endpoint = _loopback_endpoint(endpoint)
        self.model_id = resolve_model_id(model_id) if str(model_id).strip() else self.DEFAULT_MODEL_ID
        self.transport = transport or _http_transport
        self.request_timeout = max(5.0, float(request_timeout))

    def configure(
        self,
        *,
        endpoint: str | None = None,
        model_id: str | None = None,
    ) -> None:
        if endpoint is not None:
            self.endpoint = _loopback_endpoint(endpoint)
        if model_id is not None:
            self.model_id = resolve_model_id(model_id)

    def _request(
        self,
        method: str,
        path: str,
        payload: JsonObject | None = None,
        *,
        timeout: float | None = None,
    ) -> Mapping[str, Any]:
        return self.transport(
            method,
            f"{self.endpoint}{path}",
            payload,
            self.request_timeout if timeout is None else float(timeout),
        )

    def health(self) -> JsonObject:
        version_response = self._request("GET", "/api/version", timeout=4.0)
        tags_response = self._request("GET", "/api/tags", timeout=8.0)
        models = tags_response.get("models", [])
        installed = [
            str(item.get("name", ""))
            for item in models
            if isinstance(item, Mapping) and item.get("name")
        ]
        return {
            "endpoint": self.endpoint,
            "version": str(version_response.get("version", "Unknown")),
            "model_id": self.model_id,
            "model_installed": model_is_installed(self.model_id, installed),
            "installed_models": installed,
        }

    def warm(self) -> JsonObject:
        started = time.monotonic()
        response = self._request(
            "POST",
            "/api/generate",
            {
                "model": self.model_id,
                "prompt": 'Return exactly {"status":"ready"} as JSON.',
                "stream": False,
                "think": False,
                "keep_alive": "30m",
                "format": {
                    "type": "object",
                    "properties": {"status": {"type": "string"}},
                    "required": ["status"],
                    "additionalProperties": False,
                },
                "options": {
                    "temperature": 0,
                    "num_ctx": 4096,
                    "num_predict": 32,
                    "seed": 42,
                },
            },
        )
        return {
            "model_id": self.model_id,
            "elapsed_seconds": time.monotonic() - started,
            "response": str(response.get("response", "")),
        }

    def unload(self) -> JsonObject:
        self._request(
            "POST",
            "/api/generate",
            {
                "model": self.model_id,
                "prompt": "",
                "stream": False,
                "keep_alive": 0,
            },
            timeout=30.0,
        )
        return {"model_id": self.model_id, "unloaded": True}

    def analyze_rows(
        self,
        request_id: str,
        rows: Sequence[SourceRow],
        functions: Sequence[LibraryDefinition],
        *,
        sample_data: bool = True,
        temperature: float = 0.1,
        top_p: float = 0.9,
        context_size: int = 32768,
        response_limit: int = 4096,
    ) -> AgentRunResult:
        selected_rows = [
            row for row in rows if row.selected
        ][: self.MAX_SAMPLE_ROWS]
        if not selected_rows:
            raise OllamaClientError("No selected normalized source rows were provided")

        allowed = [item for item in functions if item.enabled]
        allowed_names = [item.name for item in allowed]
        if not allowed_names:
            raise OllamaClientError("No approved TC1 functions are enabled")

        row_payload = [
            {
                "source_row": row.row_number,
                "test_case_id": row.test_case_id,
                "description": row.description,
                "precondition": row.precondition,
                "action": row.action,
                "expected_result": row.expected_result,
                "variable": row.variable,
                "value": row.value,
                "unit": row.unit,
            }
            for row in selected_rows
        ]
        function_payload = [
            {
                "name": item.name,
                "purpose": item.description,
                "parameters": list(item.parameters),
            }
            for item in allowed
        ]
        schema: JsonObject = {
            "type": "object",
            "properties": {
                "steps": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 100,
                    "items": {
                        "type": "object",
                        "properties": {
                            "source_row": {"type": "integer"},
                            "function": {"type": "string", "enum": allowed_names},
                            "p1": {"type": "string"},
                            "p2": {"type": "string"},
                            "p3": {"type": "string"},
                            "p4": {"type": "string"},
                            "p5": {"type": "string"},
                            "description": {"type": "string"},
                            "confidence": {
                                "type": "number",
                                "minimum": 0,
                                "maximum": 1,
                            },
                        },
                        "required": [
                            "source_row",
                            "function",
                            "p1",
                            "p2",
                            "p3",
                            "p4",
                            "p5",
                            "description",
                            "confidence",
                        ],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["steps"],
            "additionalProperties": False,
        }
        system_prompt = (
            "You are the mapping agent inside a HIL test-case converter. Convert only the "
            "normalized source rows supplied by the application into TC1 steps. Use only the "
            "approved function names. For each function, map its listed parameter signature "
            "to P1, P2, P3, P4, and P5 in that exact order. For example, xILWrite uses "
            "Variable, Value, Unit, Ramp while xILReadCompare uses Variable, Expected, "
            "Tolerance, Unit. A source row can require multiple ordered steps: include the "
            "stimulus or action and an xILReadCompare observation when its expected_result "
            "states an expected signal value or state. Do not omit expected-result "
            "verification. Leave parameters beyond the listed signature empty. Do not invent "
            "customer requirements, signals, tolerances, or evidence. Prefer an empty "
            "parameter to an invented value. Return JSON matching the supplied schema. "
            "Confidence is mapping confidence, not measured accuracy."
        )
        user_prompt = json.dumps(
            {
                "output_contract": {
                    "template": "TC1.xlsx",
                    "columns": {
                        "function": "E7:E106",
                        "p1_to_p5": "F7:J106",
                    },
                    "maximum_steps": 100,
                },
                "approved_functions": function_payload,
                "normalized_source_rows": row_payload,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        )

        started = time.monotonic()
        response = self._request(
            "POST",
            "/api/chat",
            {
                "model": self.model_id,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": False,
                "think": False,
                "keep_alive": "30m",
                "format": schema,
                "options": {
                    "temperature": max(0.0, min(1.0, float(temperature))),
                    "top_p": max(0.1, min(1.0, float(top_p))),
                    "num_ctx": max(4096, min(131072, int(context_size))),
                    "num_predict": max(256, min(8192, int(response_limit))),
                    "seed": 42,
                },
            },
        )
        message = response.get("message", {})
        content: Any = message.get("content", "") if isinstance(message, Mapping) else ""
        if isinstance(content, Mapping):
            decoded = dict(content)
            raw_content = json.dumps(content)
        else:
            raw_content = str(content)
            try:
                decoded = json.loads(raw_content)
            except json.JSONDecodeError as exc:
                raise OllamaClientError(
                    "Qwen returned text that did not match the required JSON structure"
                ) from exc
        if not isinstance(decoded, Mapping) or not isinstance(decoded.get("steps"), list):
            raise OllamaClientError("Qwen returned no structured TC1 steps")

        source_lookup = {row.row_number: row for row in selected_rows}
        fallback_row = selected_rows[0].row_number
        proposed: list[ProposedStep] = []
        for index, item in enumerate(decoded["steps"][:100], start=1):
            if not isinstance(item, Mapping):
                continue
            source_row = _integer(item.get("source_row"), fallback_row)
            source = source_lookup.get(source_row)
            function = str(item.get("function", "")).strip()
            if function not in allowed_names:
                function = "empty" if "empty" in allowed_names else allowed_names[0]
            confidence = _number(item.get("confidence"), 0.5)
            proposed.append(
                ProposedStep(
                    step_number=index,
                    function=function,
                    p1=_text(item.get("p1")),
                    p2=_text(item.get("p2")),
                    p3=_text(item.get("p3")),
                    p4=_text(item.get("p4")),
                    p5=_text(item.get("p5")),
                    source_row=source_row,
                    description=_text(item.get("description"))
                    or (source.action if source is not None else "AI-proposed TC1 step"),
                    validation_severity=ValidationSeverity.VALID,
                    approval_status=ApprovalStatus.PENDING,
                    confidence=max(0.0, min(1.0, confidence)),
                    notes=f"Generated locally by {self.model_id} from normalized sample data",
                )
            )
        if not proposed:
            raise OllamaClientError("Qwen returned an empty TC1 proposal")

        return AgentRunResult(
            request_id=request_id,
            model_id=self.model_id,
            input_row_count=len(selected_rows),
            input_source_rows=tuple(row.row_number for row in selected_rows),
            proposed_steps=proposed,
            elapsed_seconds=time.monotonic() - started,
            used_sample_data=sample_data,
            raw_excerpt=raw_content[:2000],
        )


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _integer(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return int(default)


def _number(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


class _WorkerSignals(QObject):
    completed = Signal(str, object)
    failed = Signal(str, str)


class _Worker(QRunnable):
    def __init__(self, operation_id: str, task: Callable[[], Any]) -> None:
        super().__init__()
        self.operation_id = operation_id
        self.task = task
        self.signals = _WorkerSignals()
        self.setAutoDelete(True)

    @Slot()
    def run(self) -> None:
        try:
            result = self.task()
        except Exception as exc:  # worker boundary: forward a safe message to Qt
            self.signals.failed.emit(self.operation_id, str(exc))
            return
        self.signals.completed.emit(self.operation_id, result)


class OllamaModelService(QObject):
    """Runs Ollama operations off the GUI thread and updates shared app state."""

    operation_started = Signal(str, str)
    operation_succeeded = Signal(str, str, object)
    operation_failed = Signal(str, str, str)
    operation_cancelled = Signal(str, str)
    health_checked = Signal(bool, object)
    analysis_ready = Signal(object)
    busy_changed = Signal(bool)

    DISPLAY_NAMES = DISPLAY_NAME_BY_MODEL_ID
    MODEL_IDS = MODEL_ID_BY_DISPLAY_NAME

    def __init__(
        self,
        state: Any,
        client: OllamaClient | None = None,
        *,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.state = state
        self.client = client or OllamaClient()
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._sequence = 0
        self._operations: dict[str, tuple[str, _Worker]] = {}
        self._sync_configuration_to_state()

    @property
    def is_busy(self) -> bool:
        return bool(self._operations)

    def _sync_configuration_to_state(self) -> None:
        self.state.model_endpoint = self.client.endpoint
        self.state.model_id = self.client.model_id
        self.state.model_name = self.DISPLAY_NAMES.get(
            self.client.model_id,
            self.client.model_id,
        )
        self.state.model_provider = "Ollama"
        self.state.model_runtime_version = ""
        self.state.model_installed = False
        self.state.model_last_error = ""
        self.state.agent_last_result = None

    def configure(
        self,
        *,
        endpoint: str | None = None,
        model_id: str | None = None,
    ) -> None:
        self.client.configure(endpoint=endpoint, model_id=model_id)
        self._sync_configuration_to_state()
        self.state.set_model_status(ModelStatus.CHECKING)
        self.state.state_changed.emit()

    def check_connection(self) -> str:
        self.state.set_model_status(ModelStatus.CHECKING)
        return self._submit("health", self.client.health)

    def warm_model(self) -> str:
        self.state.set_model_status(ModelStatus.RUNNING)
        return self._submit("warm", self.client.warm)

    def stop_model(self) -> str:
        return self._submit("unload", self.client.unload)

    def analyze_source_rows(
        self,
        rows: Sequence[SourceRow],
        functions: Sequence[LibraryDefinition],
        *,
        sample_data: bool = True,
        temperature: float = 0.1,
        top_p: float = 0.9,
        context_size: int = 32768,
        response_limit: int = 4096,
    ) -> str:
        self.state.set_model_status(ModelStatus.RUNNING)
        operation_id = self._next_id("analysis")
        return self._submit(
            "analysis",
            lambda: self.client.analyze_rows(
                operation_id,
                rows,
                functions,
                sample_data=sample_data,
                temperature=temperature,
                top_p=top_p,
                context_size=context_size,
                response_limit=response_limit,
            ),
            operation_id=operation_id,
        )

    def cancel(self, operation_id: str) -> bool:
        operation = self._operations.pop(operation_id, None)
        if operation is None:
            return False
        kind, _worker = operation
        self.operation_cancelled.emit(operation_id, kind)
        if kind in {"analysis", "warm"}:
            self.state.set_model_status(ModelStatus.READY)
        self.busy_changed.emit(self.is_busy)
        return True

    def cancel_all(self) -> None:
        for operation_id in list(self._operations):
            self.cancel(operation_id)
        self._pool.clear()

    def _next_id(self, kind: str) -> str:
        self._sequence += 1
        return f"{kind}-{self._sequence:04d}"

    def _submit(
        self,
        kind: str,
        task: Callable[[], Any],
        *,
        operation_id: str | None = None,
    ) -> str:
        key = operation_id or self._next_id(kind)
        worker = _Worker(key, task)
        worker.signals.completed.connect(self._completed)
        worker.signals.failed.connect(self._failed)
        self._operations[key] = (kind, worker)
        self.operation_started.emit(key, kind)
        self.busy_changed.emit(True)
        self._pool.start(worker)
        return key

    @Slot(str, object)
    def _completed(self, operation_id: str, result: Any) -> None:
        operation = self._operations.pop(operation_id, None)
        if operation is None:
            return
        kind, _worker = operation
        if kind == "health":
            installed = bool(result.get("model_installed", False))
            self.state.model_runtime_version = str(result.get("version", "Unknown"))
            self.state.model_installed = installed
            if installed:
                self.state.model_last_error = ""
            else:
                installed_names = ", ".join(
                    str(name) for name in result.get("installed_models", []) if name
                ) or "(none)"
                self.state.model_last_error = (
                    f"{self.client.model_id} is not installed in local Ollama. "
                    f"Installed: {installed_names}. "
                    f"Run: ollama pull {self.client.model_id}"
                )
            self.state.set_model_status(
                ModelStatus.READY if installed else ModelStatus.UNAVAILABLE
            )
            self.health_checked.emit(installed, result)
        elif kind == "unload":
            self.state.set_model_status(ModelStatus.STOPPED)
        elif kind == "analysis":
            self.state.agent_last_result = result
            self.state.model_last_error = ""
            self.state.set_model_status(ModelStatus.RUNNING)
            self.analysis_ready.emit(result)
        elif kind == "warm":
            self.state.model_last_error = ""
            self.state.set_model_status(ModelStatus.RUNNING)
        else:
            self.state.model_last_error = ""
            self.state.set_model_status(ModelStatus.READY)
        self.operation_succeeded.emit(operation_id, kind, result)
        self.busy_changed.emit(self.is_busy)

    @Slot(str, str)
    def _failed(self, operation_id: str, message: str) -> None:
        operation = self._operations.pop(operation_id, None)
        if operation is None:
            return
        kind, _worker = operation
        self.state.model_last_error = message
        self.state.set_model_status(
            ModelStatus.UNAVAILABLE if kind == "health" else ModelStatus.ERROR
        )
        if kind == "health":
            self.health_checked.emit(False, {"error": message})
        self.operation_failed.emit(operation_id, kind, message)
        self.busy_changed.emit(self.is_busy)
