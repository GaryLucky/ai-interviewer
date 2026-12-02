"""What the configured model can do.

Currently just one question: can it accept an image? The app asks because the
JD field offers "paste a screenshot" only when the answer is yes — showing that
affordance for a text-only model means the user pastes an image and then gets a
failure, which is a worse experience than not offering it.

This has to be derived rather than assumed. It was previously hardcoded ``True``
on the LangChain provider, which meant selecting a text-only model (DeepSeek's
``deepseek-v4-pro``, for one) still advertised image input through ``/health``.
"""

from __future__ import annotations

import logging

__all__ = ["model_supports_images"]

logger = logging.getLogger(__name__)

#: Models whose capability is known exactly, keyed by lowercased model id.
#: Populated from each provider's own model listing where we could check it —
#: DeepSeek reports ``input_modalities`` per model.
_KNOWN_MODELS: dict[str, bool] = {
    # DeepSeek: `deepseek-flash` lists ["text","image"]; `deepseek-v4-pro`
    # lists ["text"] only.
    "deepseek-flash": True,
    "deepseek-v4-pro": False,
}

#: Substring rules, checked when the model is not in the table above. Ordered
#: so more specific patterns are tried first.
_PATTERNS: tuple[tuple[str, bool], ...] = (
    # Anthropic's whole current line accepts images, but be explicit rather
    # than relying on that staying true.
    ("claude-3", True),
    ("claude-4", True),
    ("claude-opus", True),
    ("claude-sonnet", True),
    ("claude-haiku", True),
    ("claude-fable", True),
    # OpenAI vision-capable families.
    ("gpt-4o", True),
    ("gpt-4.1", True),
    ("gpt-4-turbo", True),
    ("gpt-5", True),
    ("o3", True),
    ("o4", True),
    # Known text-only families, so a name match cannot fall through to a
    # broader rule and wrongly enable the upload.
    ("deepseek-v4-pro", False),
    ("deepseek-reasoner", False),
)


def model_supports_images(provider: str, model: str) -> bool:
    """Best guess at whether ``model`` accepts image input.

    Conservative by design: an unrecognised model is reported as text-only, so
    the worst case is a hidden convenience feature rather than a failure the
    user only discovers after pasting. The configuration page exposes a manual
    override for exactly that case.
    """
    if provider == "echo":
        # Offline mode has no model at all and cannot read images.
        return False

    name = (model or "").strip().lower()
    if not name:
        return False

    known = _KNOWN_MODELS.get(name)
    if known is not None:
        return known

    for fragment, supported in _PATTERNS:
        if fragment in name:
            return supported

    logger.debug(
        "Unknown model %r for provider %r; assuming text-only. "
        "Set llm_supports_images to override.",
        model,
        provider,
    )
    return False
