from ikb.infrastructure.llm_client import LLMClient
import logging

logger = logging.getLogger(__name__)

async def self_rag_check(query: str, top_docs: list, max_retries=2) -> bool:
    """让 LLM 判断检索到的文档是否足以回答查询，如果不够则触发查询改写。"""
    llm = LLMClient()
    docs_text = "\n".join([doc[:200] for doc, _ in top_docs[:5]])  # 展示前5个文档片段
    prompt = f"""查询：{query}
检索到的文档片段：
{docs_text}
这些片段是否能够充分回答该故障诊断查询？请仅回答“是”或“否”。"""
    messages = [{"role": "user", "content": prompt}]
    resp = llm.completion(messages)
    answer = resp.choices[0].message.content.strip().lower()
    return answer == "是"