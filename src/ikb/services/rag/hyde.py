from ikb.infrastructure.llm_client import LLMClient
import logging

logger = logging.getLogger(__name__)

async def hyde_rewrite(query: str, device_model: str = None) -> str:
    """利用 LLM 生成理想诊断文档片段，用于检索。"""
    llm = LLMClient()
    prompt = f"""基于以下故障描述，生成一份理想的技术诊断文档片段，用于检索。
设备型号：{device_model or '未知'}
故障描述：{query}
要求：包含故障现象、可能原因、排查步骤等关键技术信息，50-100字。
直接输出片段，不要加任何前缀。"""
    messages = [{"role": "user", "content": prompt}]
    resp = llm.completion(messages)
    return resp.choices[0].message.content.strip()