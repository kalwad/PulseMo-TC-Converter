"""Qt-free Ollama HTTP client for the conversion pipeline."""

from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlparse

JsonObject = dict[str, Any]
Transport = Callable[[str, str, JsonObject | None, float], Mapping[str, Any]]

_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


class OllamaError(RuntimeError):
    """Raised when the local Ollama API cannot complete a request."""

    def __init__(self, message: str, *, raw_response: str = "") -> None:
        super().__init__(message)
        self.raw_response = raw_response


class OllamaCancelled(OllamaError):
    """Raised when a running chat request is cancelled by the user."""


def _excerpt(raw: str, limit: int = 2000) -> str:
    text = str(raw or "")
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def _extract_balanced_object(text: str) -> str | None:
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def loads_model_json(raw: str) -> JsonObject:
    """Parse model chat content, tolerating markdown fences / leading prose."""

    text = str(raw or "").strip()
    if not text:
        raise OllamaError("Model returned an empty streamed response")

    candidates: list[str] = [text]
    fenced = _FENCE_RE.search(text)
    if fenced:
        candidates.append(fenced.group(1).strip())
    extracted = _extract_balanced_object(text)
    if extracted:
        candidates.append(extracted)

    seen: set[str] = set()
    for candidate in candidates:
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        try:
            decoded = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(decoded, dict):
            return decoded
        raise OllamaError(
            "Model returned an unexpected JSON shape",
            raw_response=_excerpt(text),
        )

    raise OllamaError(
        "Model returned text that was not valid JSON",
        raw_response=_excerpt(text),
    )


def _loopback_endpoint(endpoint: str) -> str:
    normalized = str(endpoint).strip().rstrip("/")
    parsed = urlparse(normalized)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Enter a complete HTTP endpoint, such as http://127.0.0.1:11434")
    if parsed.hostname.lower() not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("Only a local Ollama endpoint is allowed")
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
            raw = response.read(16 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        detail = exc.read(4096).decode("utf-8", errors="replace").strip()
        raise OllamaError(
            f"Ollama returned HTTP {exc.code}" + (f": {detail}" if detail else "")
        ) from exc
    except (TimeoutError, urllib.error.URLError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise OllamaError(f"Cannot reach local Ollama: {reason}") from exc

    if not raw:
        return {}
    try:
        decoded = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise OllamaError("Ollama returned a response that was not valid JSON") from exc
    if not isinstance(decoded, Mapping):
        raise OllamaError("Ollama returned an unexpected response shape")
    return decoded


class PipelineOllamaClient:
    """Synchronous Ollama client used by the CLI and live GUI conversion."""

    DEFAULT_ENDPOINT = "http://127.0.0.1:11434"
    # 14B is the stable supervised-demo default; 4B is faster but flakier on JSON.
    DEFAULT_MODEL_ID = "qwen3:14b"

    def __init__(
        self,
        endpoint: str = DEFAULT_ENDPOINT,
        model_id: str = DEFAULT_MODEL_ID,
        *,
        transport: Transport | None = None,
        request_timeout: float = 90.0,
        cancel_event: threading.Event | None = None,
    ) -> None:
        from hil_test_case_converter.core.model_profiles import resolve_model_id

        self.endpoint = _loopback_endpoint(endpoint)
        raw_model = str(model_id).strip() or self.DEFAULT_MODEL_ID
        try:
            self.model_id = resolve_model_id(raw_model)
        except ValueError:
            self.model_id = self.DEFAULT_MODEL_ID
        self.transport = transport or _http_transport
        self.request_timeout = max(5.0, float(request_timeout))
        self.cancel_event = cancel_event or threading.Event()
        self._active_response: Any | None = None
        self._response_lock = threading.Lock()

    def request_cancel(self) -> None:
        """Signal cancel and close any in-flight HTTP response."""

        self.cancel_event.set()
        with self._response_lock:
            response = self._active_response
            self._active_response = None
        if response is not None:
            try:
                response.close()
            except Exception:  # noqa: BLE001 — best-effort abort
                pass

    def clear_cancel(self) -> None:
        self.cancel_event.clear()

    def chat(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: JsonObject,
        temperature: float = 0.1,
        context_size: int = 4096,
        response_limit: int = 2048,
    ) -> JsonObject:
        if self.cancel_event.is_set():
            raise OllamaCancelled("Conversion cancelled before the model call started")

        # Custom transports (tests) keep the non-streaming path.
        if self.transport is not _http_transport:
            return self._chat_via_transport(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=schema,
                temperature=temperature,
                context_size=context_size,
                response_limit=response_limit,
            )
        return self._chat_streaming(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=schema,
            temperature=temperature,
            context_size=context_size,
            response_limit=response_limit,
        )

    def _chat_via_transport(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: JsonObject,
        temperature: float,
        context_size: int,
        response_limit: int,
    ) -> JsonObject:
        response = self.transport(
            "POST",
            f"{self.endpoint}/api/chat",
            self._payload(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=schema,
                temperature=temperature,
                context_size=context_size,
                response_limit=response_limit,
                stream=False,
            ),
            self.request_timeout,
        )
        return self._decode_message_content(response)

    def _chat_streaming(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: JsonObject,
        temperature: float,
        context_size: int,
        response_limit: int,
    ) -> JsonObject:
        body = json.dumps(
            self._payload(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                schema=schema,
                temperature=temperature,
                context_size=context_size,
                response_limit=response_limit,
                stream=True,
            )
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.endpoint}/api/chat",
            data=body,
            method="POST",
            headers={"Accept": "application/json", "Content-Type": "application/json"},
        )
        chunks: list[str] = []
        try:
            response = urllib.request.urlopen(request, timeout=self.request_timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read(4096).decode("utf-8", errors="replace").strip()
            raise OllamaError(
                f"Ollama returned HTTP {exc.code}" + (f": {detail}" if detail else "")
            ) from exc
        except (TimeoutError, urllib.error.URLError, OSError) as exc:
            if self.cancel_event.is_set():
                raise OllamaCancelled("Conversion cancelled while contacting Ollama") from exc
            reason = getattr(exc, "reason", exc)
            raise OllamaError(f"Cannot reach local Ollama: {reason}") from exc

        with self._response_lock:
            self._active_response = response
        try:
            while True:
                if self.cancel_event.is_set():
                    raise OllamaCancelled("Conversion cancelled during live Qwen generation")
                try:
                    line = response.readline()
                except Exception as exc:  # noqa: BLE001 — closed mid-read by cancel
                    if self.cancel_event.is_set():
                        raise OllamaCancelled(
                            "Conversion cancelled during live Qwen generation"
                        ) from exc
                    raise OllamaError(f"Ollama stream failed: {exc}") from exc
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").strip()
                if not text:
                    continue
                try:
                    packet = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise OllamaError("Ollama stream returned invalid JSON") from exc
                message = packet.get("message", {})
                if isinstance(message, Mapping):
                    piece = message.get("content", "")
                    if piece:
                        chunks.append(str(piece))
                if packet.get("done"):
                    break
        except OllamaCancelled:
            raise
        except (TimeoutError, urllib.error.URLError, OSError, ValueError, AttributeError) as exc:
            if self.cancel_event.is_set():
                raise OllamaCancelled("Conversion cancelled during live Qwen generation") from exc
            raise OllamaError(f"Ollama stream failed: {exc}") from exc
        finally:
            with self._response_lock:
                self._active_response = None
            try:
                response.close()
            except Exception:  # noqa: BLE001
                pass

        if self.cancel_event.is_set():
            raise OllamaCancelled("Conversion cancelled during live Qwen generation")

        raw = "".join(chunks)
        return loads_model_json(raw)

    def _payload(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: JsonObject,
        temperature: float,
        context_size: int,
        response_limit: int,
        stream: bool,
    ) -> JsonObject:
        return {
            "model": self.model_id,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": stream,
            "think": False,
            "keep_alive": "10m",
            "format": schema,
            "options": {
                "temperature": max(0.0, min(1.0, float(temperature))),
                "num_ctx": max(2048, min(8192, int(context_size))),
                "num_predict": max(256, min(4096, int(response_limit))),
                "seed": 42,
            },
        }

    @staticmethod
    def _decode_message_content(response: Mapping[str, Any]) -> JsonObject:
        message = response.get("message", {})
        content: Any = message.get("content", "") if isinstance(message, Mapping) else ""
        if isinstance(content, Mapping):
            return dict(content)
        return loads_model_json(str(content))
