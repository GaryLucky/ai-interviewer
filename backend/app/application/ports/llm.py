"""Application port for provider-neutral LLM access.

Every LLM call in this app goes through :class:`LLMProvider`. The rest of the
codebase never imports a vendor SDK, so swapping Claude for another backend
means adding one implementation and changing ``LLM_PROVIDER`` in the env.

Two deliberate constraints shape this interface:

1. **Structured output is the only generation mode.** Question generation and
   report generation both return JSON validated against a schema. Prose is
   never parsed with regexes.
2. **The system prompt is the cacheable part.** Interview calls share a large
   stable prefix (interviewer persona + JD + resume); only the Q&A history
   grows. Providers are expected to mark the system prompt as cacheable and
   keep the volatile messages after it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Mapping, Protocol, Sequence, runtime_checkable

__all__ = [
    "Effort",
    "GenerationRequest",
    "GenerationResult",
    "LLMError",
    "LLMProvider",
    "Message",
]

#: Reasoning depth hint. Providers that have no equivalent concept may ignore
#: it; Anthropic maps it to ``output_config.effort``.
Effort = Literal["low", "medium", "high", "xhigh", "max"]

#: Provider-neutral chat message. Text-only on purpose: the interview sends
#: structured *text* context (JD, resume, prior answers), never images.
Message = Mapping[str, str]


class LLMError(RuntimeError):
    """Raised when a generation call fails.

    The API layer converts this into a 502 so the client can offer a retry
    without losing answers that were already submitted.
    """

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.retryable = retryable


@dataclass(frozen=True)
class GenerationRequest:
    """One structured generation call.

    Attributes:
        system: Stable prefix shared by *every* call in one interview —
            persona, rules, JD, resume. Providers must mark this cacheable.
            Because all three call types (question, assessment, report) send
            byte-identical ``system`` text, they share one cached prefix and
            the per-call wording lives in ``task`` instead.
        task: The instruction specific to this call, rendered *after* the
            cache breakpoint so it does not invalidate the shared prefix.
        messages: Volatile conversation turns, ordered oldest first. Must come
            after the system prompt in the rendered request.
        schema: JSON Schema describing the required response shape. Callers
            must stick to the subset both Anthropic structured outputs and the
            offline provider support: no ``minLength``/``maxLength``/
            ``minimum``/``maximum``/``minItems``/``maxItems``, and every object
            needs ``additionalProperties: false`` plus an explicit ``required``.
        schema_name: Stable identifier for the schema. Used for provider-side
            schema caching and to let the offline provider look up canned data.
        model: Model id to use. Callers pass a fast model for cheap routing
            decisions and the main model for question/report generation.
        effort: Reasoning depth hint.
        max_tokens: Output ceiling. Reasonable default; raise it for reports.
        timeout_seconds: Wall-clock ceiling for one attempt, overriding the
            provider default. Worth setting per call site: the cost of a
            request that is never answered is exactly this value, so an
            interactive call should fail fast while a one-off large report can
            afford to wait.
        max_attempts: Attempt budget for this call, overriding the provider
            default. Attempts are the lever that turns a flaky upstream into a
            working one — see the note on retry budgets in
            ``openai_compatible.py``.
        temperature: Only honoured by providers that support sampling. Claude
            Opus 5 rejects sampling parameters, so the Anthropic provider
            ignores this.
    """

    system: str
    messages: Sequence[Message]
    schema: Mapping[str, Any]
    schema_name: str
    model: str
    task: str = ""
    effort: Effort = "medium"
    max_tokens: int = 4096
    timeout_seconds: float | None = None
    max_attempts: int | None = None
    temperature: float | None = None


@dataclass(frozen=True)
class GenerationResult:
    """A validated structured response.

    Attributes:
        data: Parsed object matching the requested schema.
        model: Model that actually served the request. May differ from the
            requested model (e.g. server-side fallback).
        usage: Token accounting, provider-specific keys. Empty when unknown.
        refused: True when the provider declined on safety grounds. Callers
            should surface this rather than retrying the identical prompt.
    """

    data: dict[str, Any]
    model: str
    usage: Mapping[str, Any] = field(default_factory=dict)
    refused: bool = False


@runtime_checkable
class LLMProvider(Protocol):
    """Structural type every provider implements."""

    #: Short identifier, used in logs and the ``/health`` payload.
    name: str

    #: Whether :meth:`extract_text_from_image` is actually implemented.
    #: Advertised so the JD-image endpoint can feature-detect and return a
    #: clear message instead of failing after the user picks a file.
    supports_images: bool

    async def generate_structured(self, request: GenerationRequest) -> GenerationResult:
        """Run one structured generation call.

        Raises:
            LLMError: The call failed. ``retryable`` tells the caller whether
                offering a retry makes sense.
        """
        ...

    async def extract_text_from_image(
        self,
        image: bytes,
        *,
        media_type: str,
        instruction: str,
        model: str,
    ) -> str:
        """Read text out of an image (e.g. a screenshot of a job posting).

        Kept separate from :meth:`generate_structured` on purpose: it runs
        once, up front, and its output is plain text. Everything downstream —
        question generation, follow-ups, the report — stays text-only, so no
        provider needs multimodal messages in the interview loop.

        Raises:
            LLMError: ``retryable=False`` when the provider does not support
                images at all.
        """
        ...

    async def aclose(self) -> None:
        """Release any held resources. Safe to call more than once."""
        ...
