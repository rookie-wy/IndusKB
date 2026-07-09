def build_context(top_docs: list, max_tokens=3000) -> str:
    """将排序后的文档片段拼接成上下文，对长文档可后续生成摘要。"""
    context = ""
    for doc, score in top_docs:
        if len(context) + len(doc) > max_tokens:
            break
        context += doc + "\n"
    return context.strip()