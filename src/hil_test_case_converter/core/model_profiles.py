"""Approved local Ollama model profiles shared by Settings, AI page, and clients."""

from __future__ import annotations

# Display label → Ollama tag. Keep Settings combo and AI dropdown in sync via this table.
APPROVED_MODEL_PROFILES: tuple[tuple[str, str], ...] = (
    ("Qwen3 4B", "qwen3:4b"),
    ("Qwen3 8B", "qwen3:8b"),
    ("Qwen3 14B Q4_K_M", "qwen3:14b"),
    ("Qwen3.6 27B", "qwen3.6:27b"),
)

DISPLAY_NAME_BY_MODEL_ID: dict[str, str] = {
    model_id: display for display, model_id in APPROVED_MODEL_PROFILES
}
MODEL_ID_BY_DISPLAY_NAME: dict[str, str] = {
    display: model_id for display, model_id in APPROVED_MODEL_PROFILES
}
APPROVED_MODEL_DISPLAY_NAMES: tuple[str, ...] = tuple(
    display for display, _model_id in APPROVED_MODEL_PROFILES
)


def resolve_model_id(display_or_id: str) -> str:
    """Map an approved display name or Ollama tag to a canonical model id.

    Unknown tags are rejected so Settings / QSettings cannot silently point at
    a non-approved model string.
    """

    text = str(display_or_id or "").strip()
    if not text:
        raise ValueError("The Ollama model identifier cannot be blank")
    if text in MODEL_ID_BY_DISPLAY_NAME:
        return MODEL_ID_BY_DISPLAY_NAME[text]
    lowered = text.lower()
    for model_id in DISPLAY_NAME_BY_MODEL_ID:
        if model_id.lower() == lowered:
            return model_id
    approved = ", ".join(model_id for model_id in DISPLAY_NAME_BY_MODEL_ID)
    raise ValueError(f"Unsupported model {text!r}. Approved tags: {approved}")


def model_is_installed(model_id: str, installed: list[str]) -> bool:
    """True when Ollama lists an exact or compatible tag for ``model_id``."""

    wanted = str(model_id or "").strip().lower()
    if not wanted:
        return False
    names = [str(name).strip().lower() for name in installed if str(name).strip()]
    if wanted in names or f"{wanted}:latest" in names:
        return True
    for name in names:
        if name.startswith(f"{wanted}-") or name.startswith(f"{wanted}:"):
            return True
        if wanted.startswith(f"{name}-") or wanted.startswith(f"{name}:"):
            return True
    return False
