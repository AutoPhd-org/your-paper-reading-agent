"""Tests for the central provider registry — the single source of truth.

Adding a new vendor is a one-place edit in ``ppagent.providers``. These tests
are the regression surface that catches drift if a vendor's endpoint,
default model, detection pattern, or thinking payload is misconfigured.
"""

from __future__ import annotations

import pytest

from ppagent.providers import (
    CUSTOM_KEY,
    DEFAULT_REASONING_EFFORT,
    PROVIDERS,
    REASONING_EFFORTS,
    REASONING_MODEL_HINTS,
    ProviderSpec,
    detect_provider,
    get_provider,
    is_reasoning_model,
    normalize_reasoning_effort,
    thinking_extra_body_for,
    thinking_request_kwargs_for,
)


# ---------------------------------------------------------------------------
# Registry integrity
# ---------------------------------------------------------------------------


class TestRegistryIntegrity:
    def test_keys_are_unique(self) -> None:
        keys = [p.key for p in PROVIDERS]
        assert len(keys) == len(set(keys)), f"duplicate provider keys: {keys}"

    def test_each_provider_detects_from_its_own_base_url(self) -> None:
        """A provider's own default base_url must detect back to itself.

        ``custom`` is exempt: it has no base_url and always detects to itself.
        """
        for spec in PROVIDERS:
            assert detect_provider(spec.base_url) == spec.key, (
                f"{spec.key!r} base_url {spec.base_url!r} does not detect to itself"
            )

    def test_custom_is_last_and_present(self) -> None:
        assert PROVIDERS[-1].key == CUSTOM_KEY

    def test_get_provider_round_trip(self) -> None:
        for spec in PROVIDERS:
            assert get_provider(spec.key) is spec
        assert get_provider("does-not-exist") is None


# ---------------------------------------------------------------------------
# detect_provider
# ---------------------------------------------------------------------------


class TestDetectProvider:
    def test_none_and_empty_fall_back_to_custom(self) -> None:
        assert detect_provider(None) == CUSTOM_KEY
        assert detect_provider("") == CUSTOM_KEY

    def test_unknown_url_falls_back_to_custom(self) -> None:
        assert detect_provider("https://my-internal-proxy.corp/v1") == CUSTOM_KEY

    def test_case_insensitive(self) -> None:
        assert detect_provider("HTTPS://API.OPENAI.COM/V1") == "openai"
        assert detect_provider("https://Api.DeepSeek.Com") == "deepseek"

    @pytest.mark.parametrize(
        "url,key",
        [
            ("https://api.openai.com/v1", "openai"),
            ("https://api.deepseek.com", "deepseek"),
            ("https://api.deepseek.com/v1", "deepseek"),
            ("https://api.mistral.ai/v1", "mistral"),
            ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini"),
            ("https://api.anthropic.com/v1", "anthropic"),
            ("https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen"),
            # kimi_cn patterns (moonshot.cn, kimi.ai) are checked before kimi_ai.
            ("https://api.moonshot.cn/v1", "kimi_cn"),
            ("https://kimi.ai/v1", "kimi_cn"),
            ("https://api.moonshot.ai/v1", "kimi_ai"),
            ("https://open.bigmodel.cn/api/paas/v4", "glm"),
            # zai's coding endpoint must detect to zai, not fall through to glm,
            # even though both share the "z.ai" substring.
            ("https://api.z.ai/api/coding/paas/v4", "zai"),
            ("https://api.x.ai/v1", "grok"),
            ("https://api.stepfun.ai/v1", "stepfun"),
            ("https://api.minimax.io/v1", "minimax"),
            ("https://api.xiaomimimo.com/v1", "mimo"),
            ("https://ark.cn-beijing.volces.com/api/v3", "doubao"),
            ("https://api.hunyuan.cloud.tencent.com", "tencent"),
        ],
    )
    def test_known_urls(self, url: str, key: str) -> None:
        assert detect_provider(url) == key


# ---------------------------------------------------------------------------
# reasoning effort normalization
# ---------------------------------------------------------------------------


class TestNormalizeReasoningEffort:
    def test_default_when_empty(self) -> None:
        assert normalize_reasoning_effort(None) == DEFAULT_REASONING_EFFORT
        assert normalize_reasoning_effort("") == DEFAULT_REASONING_EFFORT

    def test_case_and_whitespace(self) -> None:
        assert normalize_reasoning_effort(" HIGH ") == "high"

    def test_unknown_falls_back(self) -> None:
        assert normalize_reasoning_effort("turbo") == DEFAULT_REASONING_EFFORT

    def test_all_canonical_values_accepted(self) -> None:
        for level in REASONING_EFFORTS:
            assert normalize_reasoning_effort(level) == level


# ---------------------------------------------------------------------------
# thinking_extra_body_for — effort-aware payloads
# ---------------------------------------------------------------------------


class TestThinkingExtraBody:
    def test_reasoning_effort_vendors_pass_through_medium(self) -> None:
        for url in [
            "https://api.openai.com/v1",
            "https://generativelanguage.googleapis.com/v1beta/openai",
            "https://api.x.ai/v1",
            "https://api.stepfun.ai/v1",
            "https://api.mistral.ai/v1",
        ]:
            assert thinking_extra_body_for(url, "medium") == {
                "reasoning_effort": "medium"
            }, url

    def test_openai_effort_levels(self) -> None:
        url = "https://api.openai.com/v1"
        # Chat Completions documents minimal|low|medium|high only. Values
        # outside that ladder fold onto the nearest valid level (never sent
        # verbatim — they'd be rejected).
        assert thinking_extra_body_for(url, "low") == {"reasoning_effort": "low"}
        assert thinking_extra_body_for(url, "medium") == {
            "reasoning_effort": "medium"
        }
        # xhigh/max are not Chat-Completions values → clamp down to high.
        assert thinking_extra_body_for(url, "xhigh") == {"reasoning_effort": "high"}
        assert thinking_extra_body_for(url, "max") == {"reasoning_effort": "high"}
        # none is Responses-only/model-dependent → clamp up to minimal.
        assert thinking_extra_body_for(url, "none") == {"reasoning_effort": "minimal"}

    def test_grok_maps_xhigh_to_high(self) -> None:
        # xAI only documents low|medium|high.
        assert thinking_extra_body_for("https://api.x.ai/v1", "xhigh") == {
            "reasoning_effort": "high"
        }
        assert thinking_extra_body_for("https://api.x.ai/v1", "max") == {
            "reasoning_effort": "high"
        }

    def test_stepfun_maps_minimal_to_low(self) -> None:
        assert thinking_extra_body_for("https://api.stepfun.ai/v1", "minimal") == {
            "reasoning_effort": "low"
        }

    def test_deepseek_thinking_plus_effort(self) -> None:
        url = "https://api.deepseek.com"
        # Official: high|max; low/medium map to high; xhigh maps to max.
        assert thinking_extra_body_for(url, "medium") == {
            "thinking": {"type": "enabled"},
            "reasoning_effort": "high",
        }
        assert thinking_extra_body_for(url, "max") == {
            "thinking": {"type": "enabled"},
            "reasoning_effort": "max",
        }
        assert thinking_extra_body_for(url, "xhigh") == {
            "thinking": {"type": "enabled"},
            "reasoning_effort": "max",
        }

    def test_glm_and_zai_thinking_plus_effort(self) -> None:
        for url in [
            "https://open.bigmodel.cn/api/paas/v4",
            "https://api.z.ai/api/coding/paas/v4",
        ]:
            body = thinking_extra_body_for(url, "high")
            assert body == {
                "thinking": {"type": "enabled"},
                "reasoning_effort": "high",
            }, url
            assert thinking_extra_body_for(url, "max")["reasoning_effort"] == "max"

    def test_doubao_thinking_plus_effort(self) -> None:
        url = "https://ark.cn-beijing.volces.com/api/v3"
        # Official Volcengine docs enumerate the full 7-step ladder
        # (none/xhigh/max are model-restricted). Values pass through verbatim.
        assert thinking_extra_body_for(url, "minimal") == {
            "thinking": {"type": "enabled"},
            "reasoning_effort": "minimal",
        }
        assert thinking_extra_body_for(url, "max") == {
            "thinking": {"type": "enabled"},
            "reasoning_effort": "max",
        }
        assert thinking_extra_body_for(url, "xhigh") == {
            "thinking": {"type": "enabled"},
            "reasoning_effort": "xhigh",
        }

    def test_thinking_toggle_vendors(self) -> None:
        expected = {"thinking": {"type": "enabled"}}
        for url in [
            "https://api.moonshot.ai/v1",
            "https://api.moonshot.cn/v1",
            "https://api.minimax.io/v1",
            "https://api.xiaomimimo.com/v1",
            "https://api.hunyuan.cloud.tencent.com",
        ]:
            # Effort is ignored for toggle-only providers.
            assert thinking_extra_body_for(url, "high") == expected, url
            assert thinking_extra_body_for(url, "low") == expected, url

    def test_qwen_enable_thinking_and_budget(self) -> None:
        url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
        assert thinking_extra_body_for(url, "medium") == {
            "enable_thinking": True,
            "thinking_budget": 8192,
        }
        assert thinking_extra_body_for(url, "high") == {
            "enable_thinking": True,
            "thinking_budget": 16384,
        }
        low = thinking_extra_body_for(url, "low")
        assert low is not None
        assert low["enable_thinking"] is True
        assert low["thinking_budget"] < 8192
        # "none" disables thinking entirely (per Qwen docs: thinking_budget=0
        # turns it off); do not send enable_thinking=True with no budget.
        assert thinking_extra_body_for(url, "none") == {"enable_thinking": False}

    def test_anthropic_adaptive_thinking_and_effort(self) -> None:
        url = "https://api.anthropic.com/v1"
        assert thinking_extra_body_for(url, "medium") == {
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": "medium"},
        }
        assert thinking_extra_body_for(url, "max") == {
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": "max"},
        }
        # xhigh not in Anthropic ladder (docs: low|medium|high|max) → max.
        assert thinking_extra_body_for(url, "xhigh") == {
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": "max"},
        }
        # none not in Anthropic ladder → low
        assert thinking_extra_body_for(url, "none") == {
            "thinking": {"type": "adaptive"},
            "output_config": {"effort": "low"},
        }

    def test_custom_returns_none(self) -> None:
        assert thinking_extra_body_for(None) is None
        assert thinking_extra_body_for("https://unknown.example/v1") is None

    def test_default_effort_when_omitted(self) -> None:
        body = thinking_extra_body_for("https://api.openai.com/v1")
        assert body == {"reasoning_effort": DEFAULT_REASONING_EFFORT}


# ---------------------------------------------------------------------------
# thinking_request_kwargs_for — Responses API shape
# ---------------------------------------------------------------------------


class TestThinkingRequestKwargs:
    def test_chat_completions_use_extra_body(self) -> None:
        kwargs = thinking_request_kwargs_for(
            "https://api.openai.com/v1", "high", use_responses=False
        )
        assert kwargs == {"extra_body": {"reasoning_effort": "high"}}

    def test_responses_api_uses_reasoning_effort_object(self) -> None:
        kwargs = thinking_request_kwargs_for(
            "https://api.openai.com/v1", "high", use_responses=True
        )
        assert kwargs == {"reasoning": {"effort": "high"}}

    def test_responses_api_grok(self) -> None:
        kwargs = thinking_request_kwargs_for(
            "https://api.x.ai/v1", "low", use_responses=True
        )
        assert kwargs == {"reasoning": {"effort": "low"}}

    def test_deepseek_responses_false_keeps_toggle_and_effort(self) -> None:
        kwargs = thinking_request_kwargs_for(
            "https://api.deepseek.com", "max", use_responses=False
        )
        assert kwargs == {
            "extra_body": {
                "thinking": {"type": "enabled"},
                "reasoning_effort": "max",
            }
        }

    def test_custom_empty(self) -> None:
        assert thinking_request_kwargs_for(None, "medium") == {}


# ---------------------------------------------------------------------------
# is_reasoning_model
# ---------------------------------------------------------------------------


class TestIsReasoningModel:
    @pytest.mark.parametrize(
        "model",
        [
            "deepseek-reasoner",
            "DeepSeek-R1",
            "qwq-32b",
            "qwq-plus",
            "magistral-medium-latest",
            "grok-4",
            "step-3",
            "mimo-v2-preview",
            "glm-5-air",
            "glm-4.7",
            "doubao-seed-1-6",
        ],
    )
    def test_detected_as_reasoning(self, model: str) -> None:
        assert is_reasoning_model(model) is True

    @pytest.mark.parametrize(
        "model",
        [
            "gpt-4o",
            "claude-3-5-sonnet",
            "qwen-plus",
            "moonshot-v1-8k",
            "mistral-large-latest",
            "abab6.5-chat",
        ],
    )
    def test_not_reasoning(self, model: str) -> None:
        assert is_reasoning_model(model) is False

    def test_hints_are_lowercase(self) -> None:
        # Registry invariant: hints are matched against a lowercased model name,
        # so any uppercase hint would silently never match.
        assert all(h == h.lower() for h in REASONING_MODEL_HINTS)


# ---------------------------------------------------------------------------
# Spec shape — guards future ProviderSpec additions against silent mistakes.
# ---------------------------------------------------------------------------


class TestProviderSpecShape:
    def test_all_fields_populated(self) -> None:
        for spec in PROVIDERS:
            assert isinstance(spec, ProviderSpec)
            assert spec.key, f"empty key: {spec}"
            assert spec.name, f"empty name: {spec}"
            # default_model may be "" only for custom.
            if spec.key != CUSTOM_KEY:
                assert spec.default_model, f"{spec.key} has no default_model"

    def test_custom_has_no_patterns(self) -> None:
        assert get_provider(CUSTOM_KEY).url_patterns == ()
        assert get_provider(CUSTOM_KEY).base_url is None

    def test_thinking_kind_consistent_with_efforts(self) -> None:
        for spec in PROVIDERS:
            if spec.thinking_kind in ("reasoning_effort", "thinking_plus_effort", "anthropic"):
                assert spec.thinking_efforts, (
                    f"{spec.key} uses {spec.thinking_kind} but has empty thinking_efforts"
                )
            if spec.thinking_kind == "none":
                assert not spec.thinking_efforts
