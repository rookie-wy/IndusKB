"""上下文构建：按重排顺序拼接片段，上限字符数（继承 v2.2 的 3000 字符语义）。"""
from __future__ import annotations

from agent.core.config import get_settings


def build_context(docs: list, max_chars: int | None = None) -> str:
    """docs: list[RetrievedDoc]。按序拼接 chunk 直到达到上限。

    修复：原先判断条件为 `total + len(chunk) > limit and parts`，当**首个**分块自身
    就超过上限时 `parts` 为空、条件为假，整个超长分块被原样放入，实际上限失效
    （可能撑爆 LLM 上下文窗口）。现在首块同样按剩余额度截断。
    """
    # 显式传入 max_chars=0 表示"不提供上下文"；仅当未传入（None）时才取配置默认值。
    # 原实现用 `max_chars or default`，0 被当作假值静默回退到 3000，与调用方意图相反。
    limit = get_settings().context_max_chars if max_chars is None else max_chars
    if limit <= 0:
        return ""
    parts: list[str] = []
    total = 0
    for doc in docs:
        chunk = getattr(doc, "chunk", str(doc))
        if not chunk:
            continue
        remain = limit - total
        if remain <= 0:
            break
        if len(chunk) > remain:
            # 剩余额度足够放下有意义片段时才截断追加，否则直接结束
            if remain > 50:
                parts.append(chunk[:remain])
            break
        parts.append(chunk)
        total += len(chunk) + 1  # +1 为拼接换行符
    return "\n".join(parts)
