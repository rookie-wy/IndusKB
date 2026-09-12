"""上下文构建：按重排顺序拼接片段，上限字符数（继承 v2.2 的 3000 字符语义）。"""
from __future__ import annotations

from agent.core.config import get_settings


def build_context(docs: list, max_chars: int | None = None) -> str:
    """docs: list[RetrievedDoc]。按序拼接 chunk 直到达到上限。"""
    limit = max_chars or get_settings().context_max_chars
    parts: list[str] = []
    total = 0
    for doc in docs:
        chunk = getattr(doc, "chunk", str(doc))
        if not chunk:
            continue
        if total + len(chunk) > limit and parts:
            remain = limit - total
            if remain > 50:
                parts.append(chunk[:remain])
            break
        parts.append(chunk)
        total += len(chunk) + 1
        if total >= limit:
            break
    return "\n".join(parts)
