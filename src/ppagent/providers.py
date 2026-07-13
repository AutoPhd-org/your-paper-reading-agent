"""Single source of truth for LLM provider knowledge.

Everything vendor-specific — endpoints, default models, how a provider is
detected from a ``base_url``, and the per-provider "thinking/reasoning"
parameters — lives here. To support a new provider, add one ``ProviderSpec``
to :data:`PROVIDERS`; both :mod:`ppagent.llm` and :mod:`ppagent.tui` pick it
up automatically.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


# ---------------------------------------------------------------------------
# Reasoning effort
# ---------------------------------------------------------------------------

# Canonical effort ladder used in config / TUI. Each provider maps these onto
# its own native parameter names and allowed values (see official API docs).
REASONING_EFFORTS: tuple[str, ...] = (
    "none",
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
)
DEFAULT_REASONING_EFFORT = "medium"

# How a provider expects thinking/reasoning to be expressed in the request body.
# Documented shapes come from each vendor's official API docs (fetched 2026-07).
ThinkingKind = Literal[
    "reasoning_effort",  # flat reasoning_effort=...
    "thinking_toggle",  # thinking={type: enabled|disabled} only
    "thinking_plus_effort",  # thinking toggle + reasoning_effort
    "qwen",  # enable_thinking + optional thinking_budget
    "anthropic",  # thinking={type: adaptive} + output_config.effort
    "none",  # no known thinking parameter
]


@dataclass(frozen=True)
class ProviderSpec:
    """Static description of one OpenAI-compatible LLM provider.

    Attributes:
        key: Canonical identifier used throughout the app (config, TUI,
            detection). ``"custom"`` is reserved for user-defined endpoints.
        name: Human-friendly name shown in the TUI.
        base_url: Default API endpoint. ``None`` for the ``"custom"`` entry
            (the user supplies their own URL).
        default_model: Model name pre-filled when a user first visits this
            provider's settings page.
        url_patterns: Substrings matched against a lowercased ``base_url`` to
            identify this provider. Order matters only relative to other specs
            whose patterns overlap — keep specific patterns first.
        thinking_kind: How this provider accepts thinking/reasoning controls.
        thinking_efforts: Effort values this provider accepts natively. Used to
            clamp/map the user-selected canonical effort. Empty means the
            provider only has an on/off thinking toggle.
        thinking_incompatible_with_tools: If True, tool_choice structured
            output must fall back to MD_JSON when thinking is enabled.
        latest_models: Stable "-latest" aliases the provider exposes which
            always route to the newest version of each model family.
        supports_responses_api: Whether the Responses API is supported.
    """

    key: str
    name: str
    base_url: str | None
    default_model: str
    url_patterns: tuple[str, ...] = field(default=())
    thinking_kind: ThinkingKind = "none"
    thinking_efforts: tuple[str, ...] = field(default=())
    supports_responses_api: bool = False
    thinking_incompatible_with_tools: bool = False
    latest_models: tuple[str, ...] = field(default=())


# Effort ladders referenced by multiple providers (from official docs, fetched 2026-07).
_EFFORTS_OPENAI: tuple[str, ...] = (
    # developers.openai.com/api/docs/guides/reasoning
    # Chat Completions: minimal|low|medium|high (the universal set).
    # Responses API additionally exposes none|max on newest models; those map
    # onto this ladder via _map_effort (none→minimal, max→high) so we never
    # send a value the Chat-Completions surface would reject.
    "minimal",
    "low",
    "medium",
    "high",
)
_EFFORTS_LMH: tuple[str, ...] = ("low", "medium", "high")
_EFFORTS_MINIMAL_HIGH: tuple[str, ...] = ("minimal", "low", "medium", "high")
_EFFORTS_DEEPSEEK: tuple[str, ...] = ("high", "max")
# Anthropic: output_config.effort — low|medium|high|max (no xhigh tier).
_EFFORTS_ANTHROPIC: tuple[str, ...] = ("low", "medium", "high", "max")
# The full 7-step canonical ladder. GLM (docs.z.ai) and Doubao (volcengine.com)
# both document this complete set; some values are model-restricted on Doubao.
_EFFORTS_FULL: tuple[str, ...] = (
    "none",
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
    "max",
)
_EFFORTS_GLM: tuple[str, ...] = _EFFORTS_FULL
_EFFORTS_MISTRAL: tuple[str, ...] = (
    "none",
    "minimal",
    "low",
    "medium",
    "high",
    "xhigh",
)


PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        key="openai",
        name="OpenAI",
        base_url="https://api.openai.com/v1",
        default_model="gpt-4o",
        url_patterns=("openai.com",),
        # docs: developers.openai.com/api/docs/guides/reasoning
        # Chat Completions: reasoning_effort; Responses: reasoning.effort
        thinking_kind="reasoning_effort",
        thinking_efforts=_EFFORTS_OPENAI,
        supports_responses_api=True,
        # Source: developers.openai.com/api/docs/models/all (June 2026).
        latest_models=("gpt-5.5", "gpt-5.4", "gpt-5.4-mini"),
    ),
    ProviderSpec(
        key="deepseek",
        name="DeepSeek",
        base_url="https://api.deepseek.com",
        default_model="deepseek-chat",
        url_patterns=("deepseek.com", "deepseek"),
        # docs: api-docs.deepseek.com/guides/thinking_mode/
        # thinking toggle + reasoning_effort high|max (low/medium→high, xhigh→max)
        thinking_kind="thinking_plus_effort",
        thinking_efforts=_EFFORTS_DEEPSEEK,
        latest_models=("deepseek-v4-flash", "deepseek-v4-pro"),
    ),
    ProviderSpec(
        key="mistral",
        name="Mistral",
        base_url="https://api.mistral.ai/v1",
        default_model="mistral-large-latest",
        url_patterns=("mistral.ai",),
        # docs: docs.mistral.ai/api/endpoint/chat — reasoning_effort enum
        thinking_kind="reasoning_effort",
        thinking_efforts=_EFFORTS_MISTRAL,
        latest_models=("mistral-medium-latest", "mistral-small-latest"),
    ),
    ProviderSpec(
        key="gemini",
        name="Google Gemini",
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        default_model="gemini-2.5-flash-latest",
        url_patterns=("googleapis.com", "google"),
        # docs: ai.google.dev/gemini-api/docs/openai — maps reasoning_effort
        # onto thinking_level / thinking_budget
        thinking_kind="reasoning_effort",
        thinking_efforts=_EFFORTS_MINIMAL_HIGH + ("none",),
        latest_models=(
            "gemini-3.1-pro-preview",
            "gemini-flash-latest",
        ),
    ),
    ProviderSpec(
        key="anthropic",
        name="Anthropic",
        base_url="https://api.anthropic.com/v1",
        default_model="claude-3-5-sonnet-latest",
        url_patterns=("anthropic.com",),
        # docs: platform.claude.com/docs/en/build-with-claude/effort
        # + adaptive-thinking: thinking.type=adaptive, output_config.effort
        thinking_kind="anthropic",
        thinking_efforts=_EFFORTS_ANTHROPIC,
        latest_models=(
            "claude-opus-4-8",
            "claude-sonnet-4-6",
            "claude-haiku-4-5",
        ),
    ),
    ProviderSpec(
        key="qwen",
        name="Qwen (Alibaba)",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        default_model="qwen-plus",
        url_patterns=("dashscope", "aliyuncs.com"),
        # docs: help.aliyun.com — enable_thinking + thinking_budget
        thinking_kind="qwen",
        thinking_efforts=_EFFORTS_LMH + ("minimal", "xhigh", "max"),
        thinking_incompatible_with_tools=True,
        latest_models=("qwen3.7-max", "qwen3.7-plus"),
    ),
    # kimi_cn must precede kimi_ai: "moonshot.cn"/"kimi.ai" are checked before
    # the broader "moonshot.ai" pattern. The patterns do not actually overlap,
    # but the ordering mirrors the original detection precedence.
    ProviderSpec(
        key="kimi_cn",
        name="Kimi (Moonshot) - China",
        base_url="https://api.moonshot.cn/v1",
        default_model="moonshot-v1-8k",
        url_patterns=("moonshot.cn", "kimi.ai"),
        # docs: platform.kimi.ai — thinking.type enabled|disabled only
        thinking_kind="thinking_toggle",
        thinking_efforts=(),
        thinking_incompatible_with_tools=True,
        latest_models=("kimi-k2.7-code", "kimi-k2.6"),
    ),
    ProviderSpec(
        key="kimi_ai",
        name="Kimi (Moonshot) - International",
        base_url="https://api.moonshot.ai/v1",
        default_model="moonshot-v1-8k",
        url_patterns=("moonshot.ai",),
        thinking_kind="thinking_toggle",
        thinking_efforts=(),
        thinking_incompatible_with_tools=True,
        latest_models=("kimi-k2.7-code", "kimi-k2.6"),
    ),
    # zai must precede glm: its base URL also contains "z.ai", but the more
    # specific "z.ai/api/coding" pattern must win for the coding token-plan
    # endpoint. Other z.ai URLs still fall through to glm below.
    ProviderSpec(
        key="zai",
        name="Z.AI (Coding Token Plan)",
        base_url="https://api.z.ai/api/coding/paas/v4",
        default_model="glm-5.2",
        url_patterns=("z.ai/api/coding",),
        # docs: docs.z.ai/guides/capabilities/thinking
        thinking_kind="thinking_plus_effort",
        thinking_efforts=_EFFORTS_GLM,
    ),
    ProviderSpec(
        key="glm",
        name="GLM (Zhipu)",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        default_model="glm-4-plus",
        url_patterns=("bigmodel.cn", "z.ai"),
        # docs: docs.z.ai/guides/capabilities/thinking (same family as zai)
        thinking_kind="thinking_plus_effort",
        thinking_efforts=_EFFORTS_GLM,
        latest_models=("glm-5.2", "glm-5v-turbo"),
    ),
    ProviderSpec(
        key="grok",
        name="Grok (xAI)",
        base_url="https://api.x.ai/v1",
        default_model="grok-latest",
        url_patterns=("x.ai",),
        # docs: docs.x.ai/developers/model-capabilities/text/reasoning
        # Chat: reasoning_effort; Responses: reasoning.effort — low|medium|high
        thinking_kind="reasoning_effort",
        thinking_efforts=_EFFORTS_LMH,
        supports_responses_api=True,
        latest_models=("grok-4.3-latest", "grok-4-latest"),
    ),
    ProviderSpec(
        key="stepfun",
        name="StepFun",
        base_url="https://api.stepfun.ai/v1",
        default_model="step-1-8k",
        url_patterns=("stepfun",),
        # docs: platform.stepfun.ai — reasoning_effort low|medium|high
        thinking_kind="reasoning_effort",
        thinking_efforts=_EFFORTS_LMH,
        latest_models=("step-3.7-flash", "step-3.5-flash"),
    ),
    ProviderSpec(
        key="minimax",
        name="MiniMax",
        base_url="https://api.minimax.io/v1",
        default_model="MiniMax-M3",
        url_patterns=("minimax",),
        # docs: platform.minimax.io — interleaved thinking; no public effort ladder
        thinking_kind="thinking_toggle",
        thinking_efforts=(),
        latest_models=("MiniMax-M3", "MiniMax-M2.7"),
    ),
    ProviderSpec(
        key="mimo",
        name="MiMo (Xiaomi)",
        base_url="https://api.xiaomimimo.com/v1",
        default_model="mimo-v1",
        url_patterns=("xiaomimimo.com", "mimo"),
        thinking_kind="thinking_toggle",
        thinking_efforts=(),
    ),
    ProviderSpec(
        key="doubao",
        name="Doubao (ByteDance)",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        default_model="doubao-seed-2-0-lite-260215",
        url_patterns=("volces.com", "volcengine.com"),
        # docs: volcengine.com/docs/82379 — thinking.type + reasoning_effort.
        # Full documented enum: none|minimal|low|medium|high|xhigh|max.
        # (none/xhigh/max are restricted to specific models e.g. glm-5-2 /
        # deepseek-v4 hosted on Ark; default is medium.)
        thinking_kind="thinking_plus_effort",
        thinking_efforts=_EFFORTS_FULL,
        latest_models=(
            "doubao-seed-evolving",
            "doubao-seed-2-1-pro-260628",
            "doubao-seed-2-1-turbo-260628",
            "doubao-seed-2-0-lite-260215",
        ),
    ),
    ProviderSpec(
        key="tencent",
        name="Tencent Hunyuan",
        base_url="https://tokenhub.tencentmaas.com/v1",
        default_model="hy3",
        url_patterns=("tencent.com", "tokenhub", "hto"),
        thinking_kind="thinking_toggle",
        thinking_efforts=(),
        latest_models=("hy3",),
    ),
    ProviderSpec(
        key="custom",
        name="Custom OpenAI Compatible",
        base_url=None,
        default_model="",
        url_patterns=(),
        thinking_kind="none",
        thinking_efforts=(),
    ),
)

# Index for O(1) lookup by key.
_PROVIDERS_BY_KEY: dict[str, ProviderSpec] = {p.key: p for p in PROVIDERS}

# Canonical key for the fallback / user-defined provider.
CUSTOM_KEY = "custom"

# Model-name substrings that indicate a reasoning/thinking model. These are
# cross-vendor heuristics: if any hint appears in the (lowercased) model name,
# structured output is forced onto the more robust MD_JSON mode.
REASONING_MODEL_HINTS: tuple[str, ...] = (
    "deepseek",
    "reasoner",
    "r1",
    "qwq",
    "qwq-plus",
    "magistral",
    "grok-4",
    "step-3",
    "mimo-v2",
    "glm-5",
    "glm-4.7",
    "doubao-seed",
)

# Qwen ``thinking_budget`` token caps mapped from canonical effort levels.
# Official docs use thinking_budget (integer); we approximate effort→budget.
_QWEN_THINKING_BUDGET: dict[str, int] = {
    "none": 0,
    "minimal": 1024,
    "low": 2048,
    "medium": 8192,
    "high": 16384,
    "xhigh": 32768,
    "max": 38912,
}


def detect_provider(base_url: str | None) -> str:
    """Identify a provider key from a ``base_url``.

    Returns the canonical provider key, or :data:`CUSTOM_KEY` when the URL is
    empty/``None`` or matches no known provider.
    """
    if not base_url:
        return CUSTOM_KEY
    base = base_url.lower()
    for spec in PROVIDERS:
        if any(pattern in base for pattern in spec.url_patterns):
            return spec.key
    return CUSTOM_KEY


def get_provider(key: str) -> ProviderSpec | None:
    """Return the :class:`ProviderSpec` registered under ``key``, or ``None``."""
    return _PROVIDERS_BY_KEY.get(key)


def normalize_reasoning_effort(effort: str | None) -> str:
    """Normalize a user/config effort string to a canonical ladder value."""
    if not effort:
        return DEFAULT_REASONING_EFFORT
    value = effort.strip().lower()
    if value not in REASONING_EFFORTS:
        return DEFAULT_REASONING_EFFORT
    return value


def _map_effort(effort: str, allowed: tuple[str, ...]) -> str:
    """Map a canonical effort onto the closest value a provider accepts.

    Mapping rules (conservative — never invent unsupported values):

    * Exact match wins.
    * ``max`` / ``xhigh`` clamp UP to the highest allowed level — a user asking
      for maximum reasoning should not be silently downgraded below the top
      tier a provider offers.
    * ``none`` / ``minimal`` clamp DOWN to the lowest allowed level.
    * Otherwise pick the nearest lower level on the canonical ladder; if none
      exists, pick the nearest higher.
    """
    if not allowed:
        return effort
    if effort in allowed:
        return effort

    # Top-of-ladder intent: give the user the highest available tier.
    if effort in ("max", "xhigh"):
        # Walk the canonical ladder top-down for the highest allowed value.
        for level in reversed(REASONING_EFFORTS):
            if level in allowed:
                return level
        return allowed[-1]

    ladder = list(REASONING_EFFORTS)
    try:
        idx = ladder.index(effort)
    except ValueError:
        return allowed[len(allowed) // 2]  # middle of allowed set

    # Prefer equal-or-lower first (don't overspend), then higher.
    for i in range(idx, -1, -1):
        if ladder[i] in allowed:
            return ladder[i]
    for i in range(idx + 1, len(ladder)):
        if ladder[i] in allowed:
            return ladder[i]
    return allowed[0]


def _deepseek_effort(effort: str) -> str:
    """DeepSeek maps low/medium→high and xhigh→max (official docs).

    DeepSeek's native enum is only ``high|max``; ``low``/``medium``/``xhigh``
    are accepted purely for OpenAI-compat and silently aliased onto those two.
    """
    if effort in ("max", "xhigh"):
        return "max"
    return "high"


def build_thinking_extra_body(
    kind: ThinkingKind,
    effort: str,
    allowed_efforts: tuple[str, ...],
) -> dict[str, Any] | None:
    """Build the chat-completions ``extra_body`` payload for one thinking kind.

    Returns ``None`` when the provider has no known thinking parameter.
    """
    effort = normalize_reasoning_effort(effort)

    if kind == "none":
        return None

    if kind == "thinking_toggle":
        # On/off only — effort is ignored; enable_thinking is the master switch.
        return {"thinking": {"type": "enabled"}}

    if kind == "reasoning_effort":
        mapped = _map_effort(effort, allowed_efforts or _EFFORTS_LMH)
        return {"reasoning_effort": mapped}

    if kind == "thinking_plus_effort":
        # thinking toggle + reasoning_effort. DeepSeek only accepts high|max
        # (low/medium→high, xhigh→max for OpenAI-compat); GLM and Doubao both
        # accept the full 7-step ladder.
        if allowed_efforts == _EFFORTS_DEEPSEEK:
            mapped = _deepseek_effort(effort)
        else:
            mapped = _map_effort(effort, allowed_efforts or _EFFORTS_LMH)
        # none/minimal with GLM can disable thinking via effort alone, but the
        # master switch already gates this function — still send enabled + effort.
        return {
            "thinking": {"type": "enabled"},
            "reasoning_effort": mapped,
        }

    if kind == "qwen":
        # enable_thinking + thinking_budget (integer token cap). Per Qwen docs,
        # thinking_budget=0 disables thinking; effort "none" turns it off.
        budget = _QWEN_THINKING_BUDGET.get(effort, _QWEN_THINKING_BUDGET["medium"])
        if budget <= 0:
            return {"enable_thinking": False}
        return {"enable_thinking": True, "thinking_budget": budget}

    if kind == "anthropic":
        # Adaptive thinking + output_config.effort (recommended over budget_tokens).
        mapped = _map_effort(effort, allowed_efforts or _EFFORTS_ANTHROPIC)
        return {
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": mapped},
        }

    return None


def thinking_extra_body_for(
    base_url: str | None,
    effort: str | None = None,
) -> dict[str, Any] | None:
    """Return the thinking ``extra_body`` for the provider behind ``base_url``.

    ``effort`` is a canonical level from :data:`REASONING_EFFORTS`. Defaults to
    :data:`DEFAULT_REASONING_EFFORT` when omitted.

    Returns ``None`` when the provider is unknown (``"custom"``) or has no
    documented thinking parameter.
    """
    spec = get_provider(detect_provider(base_url))
    if not spec or spec.thinking_kind == "none":
        return None
    return build_thinking_extra_body(
        spec.thinking_kind,
        normalize_reasoning_effort(effort),
        spec.thinking_efforts,
    )


def thinking_request_kwargs_for(
    base_url: str | None,
    effort: str | None = None,
    *,
    use_responses: bool = False,
) -> dict[str, Any]:
    """Return kwargs to merge into an OpenAI-SDK create call.

    For Chat Completions, thinking params go in ``extra_body``. For the
    Responses API (OpenAI / xAI), effort is sent as top-level
    ``reasoning={"effort": ...}`` per official docs; any remaining fields stay
    in ``extra_body``.
    """
    body = thinking_extra_body_for(base_url, effort)
    if not body:
        return {}

    if use_responses and "reasoning_effort" in body:
        # OpenAI + xAI Responses API: reasoning.effort (not flat reasoning_effort).
        effort_val = body.pop("reasoning_effort")
        kwargs: dict[str, Any] = {"reasoning": {"effort": effort_val}}
        if body:
            kwargs["extra_body"] = body
        return kwargs

    return {"extra_body": body}


def is_reasoning_model(model: str) -> bool:
    """Heuristic: does ``model`` look like a reasoning/thinking model?"""
    model_lower = model.lower()
    return any(hint in model_lower for hint in REASONING_MODEL_HINTS)


def thinking_incompatible_with_tools_for(base_url: str | None) -> bool:
    """Return whether the provider's thinking mode is incompatible with tool_choice.

    Some providers (e.g. Qwen, Kimi) reject ``tool_choice`` when thinking mode
    is enabled. For these, structured output must use MD_JSON instead of TOOLS.
    """
    spec = get_provider(detect_provider(base_url))
    return spec.thinking_incompatible_with_tools if spec else False


def supports_responses_api_for(base_url: str | None) -> bool:
    """Return whether the provider behind ``base_url`` supports the Responses API."""
    if not base_url:
        return False
    spec = get_provider(detect_provider(base_url))
    return spec.supports_responses_api if spec else False
