"""LLM 用量累计：按请求（contextvar）累计 token 与费用。

设计依据：ARCHITECTURE §2 明确「agent 禁止直接写业务库」，因此 agent 只负责
**采集**用量并随内部响应返回，由 Go 网关写入 `cost_records` 表。

此前 `cost_records` 表与 domain 结构体虽已定义，但没有任何代码写入，
导致「LLM 调用耗时/Token 记录」这项可观测性能力形同虚设。
"""
from __future__ import annotations

import contextvars
from dataclasses import dataclass, field


@dataclass
class UsageAccumulator:
    """单次诊断请求内所有 LLM 调用的累计用量。"""

    calls: int = 0
    tokens_prompt: int = 0
    tokens_completion: int = 0
    cost: float = 0.0
    models: dict[str, int] = field(default_factory=dict)

    def record(self, model: str, prompt_tokens: int, completion_tokens: int, cost: float) -> None:
        self.calls += 1
        self.tokens_prompt += max(prompt_tokens, 0)
        self.tokens_completion += max(completion_tokens, 0)
        self.cost += max(cost, 0.0)
        self.models[model] = self.models.get(model, 0) + 1

    def primary_model(self) -> str:
        """返回调用次数最多的模型名（用于 cost_records.model_name）。"""
        if not self.models:
            return ""
        return max(self.models.items(), key=lambda kv: kv[1])[0]

    def to_dict(self) -> dict:
        return {
            "model": self.primary_model(),
            "calls": self.calls,
            "tokens_prompt": self.tokens_prompt,
            "tokens_completion": self.tokens_completion,
            "cost": round(self.cost, 8),
        }


_usage_var: contextvars.ContextVar[UsageAccumulator | None] = contextvars.ContextVar(
    "llm_usage", default=None
)


def begin_usage() -> UsageAccumulator:
    """开始累计（每个请求调用一次）。"""
    acc = UsageAccumulator()
    _usage_var.set(acc)
    return acc


def current_usage() -> UsageAccumulator | None:
    return _usage_var.get()


def record_usage(model: str, prompt_tokens: int, completion_tokens: int, cost: float) -> None:
    """记录一次 LLM 调用；未开启累计时静默忽略。"""
    acc = _usage_var.get()
    if acc is not None:
        acc.record(model, prompt_tokens, completion_tokens, cost)
