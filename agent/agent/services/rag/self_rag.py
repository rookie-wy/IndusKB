"""Self-RAG 自校验：LLM 判断检索片段是否足以回答（修复 v2.2 精确 == '是' 的误判）。"""
from __future__ import annotations

from agent.core.clients import get_llm
from agent.core.logging_config import logger

_PROMPT = (
    "你是检索质量审查员。根据下面的故障诊断问题和检索到的文档片段，"
    "判断这些片段是否足以支撑一次可靠的故障诊断。只需回答「是」或「否」。"
)

# 明确否定（优先判定）
_NEGATIVE_PREFIXES = ("否", "不", "no", "n", "false", "insufficient", "not")
# 肯定表述。注意：不能用单字母 "y" 作前缀——"you are wrong" 会因首字母被误判为充分。
_AFFIRMATIVE_PREFIXES = ("是", "yes", "true", "sufficient", "suffisant", "yep", "yeah", "ok")
_AFFIRMATIVE_EXACT = {"y", "✔", "✓"}


def is_sufficient_reply(answer: str) -> bool:
    """判定 LLM 回复是否为肯定；仅当明确否定时返回 False。"""
    normalized = (answer or "").strip().lower().strip("。.!！?？ \t\n")
    if not normalized:
        return False
    if normalized in _AFFIRMATIVE_EXACT:
        return True
    if any(normalized.startswith(p) for p in _NEGATIVE_PREFIXES):
        return False
    return any(normalized.startswith(p) for p in _AFFIRMATIVE_PREFIXES)


def self_rag_check(query: str, docs: list, top_n: int = 5, snippet_chars: int = 200) -> bool:
    """docs: list[RetrievedDoc] 或任何带 .chunk 属性的对象。异常时默认充分（不阻断主流程）。"""
    if not docs:
        return False
    snippets = "\n".join(
        f"[片段{i + 1}] {getattr(d, 'chunk', '')[:snippet_chars]}" for i, d in enumerate(docs[:top_n])
    )
    try:
        reply = get_llm().completion(
            [
                {"role": "system", "content": _PROMPT},
                {"role": "user", "content": f"问题：{query}\n\n{snippets}"},
            ],
            temperature=0.0,
            max_tokens=5,
        )
        return is_sufficient_reply(reply)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Self-RAG 校验失败，默认判定充分", extra={"extra_fields": {"error": str(exc)}})
        return True
