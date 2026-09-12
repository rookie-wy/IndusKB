from ikb.infrastructure.llm_client import LLMClient
from ikb.infrastructure.guardrails import scan_input
from ikb.models.schemas.fault_schema import FaultEntity
from ikb.services.parsing.parser_utils import enforce_structured_output
import logging

logger = logging.getLogger(__name__)

@enforce_structured_output(FaultEntity, max_retries=2)
async def extract_fault_entity(query: str, language: str = "zh") -> str:
    """
    调用 LLM 提取故障实体，如果源语言非中文，同时翻译为中文。
    返回 LLM 原始输出字符串，装饰器负责解析和校验。
    """
    scan_input(query)
    llm = LLMClient()

    prompt = f"""从以下用户输入中提取故障信息，以JSON格式返回，字段如下：
- device_model: 设备型号（如"AH-850"）
- part_name: 可能故障的部件名称（可选）
- fault_code: 故障代码（可选，如"E-107"）
- symptoms: 故障现象列表（字符串数组）
- normalized_text: 翻译或整理后的标准中文描述（如果输入是中文则保持原样，如果是其他语言则翻译为中文）

用户输入：{query}

语言偏好：{language}（如果用户输入非中文，请先将内容翻译为中文，然后填入 normalized_text）
直接输出JSON，不要加任何说明文字。
"""
    messages = [{"role": "user", "content": prompt}]
    resp = llm.completion(messages, response_format={"type": "json_object"})
    content = resp.choices[0].message.content.strip()
    return content