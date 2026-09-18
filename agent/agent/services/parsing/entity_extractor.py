"""故障实体提取：多语言输入 → 标准中文结构化 FaultEntity（继承 v2.2 能力）。"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from agent.core.clients import get_llm
from agent.services.parsing.parser_utils import enforce_structured_output


class FaultEntity(BaseModel):
    # device_model / normalized_text 给予默认值：这两个字段只有 prompt 约束、无结构约束，
    # LLM 漏字段时原先会触发 ValidationError 并重试两次后抛错，
    # 使「设备漏油」这类未提及型号的普通提问整条诊断失败。
    device_model: str = Field(default="unknown", description="设备型号，如 AH-850；无法识别时填 unknown")
    part_name: Optional[str] = None
    fault_code: Optional[str] = None
    symptoms: list[str] = Field(default_factory=list)
    normalized_text: str = Field(default="", description="翻译并标准化后的中文故障描述")


_SYSTEM_PROMPT = (
    "你是工业设备售后领域的实体抽取助手。从用户输入中抽取设备型号、部件名、故障代码、故障症状，"
    "并输出 JSON 对象，字段为：device_model(字符串)、part_name(字符串或null)、fault_code(字符串或null)、"
    "symptoms(字符串数组)、normalized_text(中文标准化故障描述)。"
    "如果输入不是中文，先翻译为中文再抽取。只输出 JSON，不要输出任何其他内容。"
)


@enforce_structured_output(FaultEntity, max_retries=2)
def extract_fault_entity(query: str, language: str = "zh", retry_hint: str | None = None) -> str:
    """调用 LLM 抽取实体，返回原始 JSON 字符串（由装饰器解析校验）。

    retry_hint 由重试装饰器注入，用于在首次输出不可解析时追加纠正指令，
    避免以同一 prompt 反复得到同样的非法输出。
    """
    llm = get_llm()
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": f"[{language}] {query}"},
    ]
    if retry_hint:
        messages.append({"role": "user", "content": retry_hint})
    return llm.completion(
        messages,
        temperature=0.0,
        max_tokens=500,
        response_format={"type": "json_object"},
    )
