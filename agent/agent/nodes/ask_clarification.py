"""节点：生成反问（引导诊断）。"""
from __future__ import annotations

from agent.core.clients import get_llm
from agent.core.logging_config import logger
from agent.state import DiagnoseState


def ask_clarification_node(state: DiagnoseState) -> dict:
    entity = state.get("fault_entity") or {}
    context = state.get("context") or ""
    prompt = (
        f"设备型号：{entity.get('device_model', '未知')}\n"
        f"故障症状：{'、'.join(entity.get('symptoms') or []) or state['query']}\n"
        f"参考上下文：{context[:500]}\n\n"
        "为区分最可能的故障原因，请向现场工程师提出一个最有区分力的补充问题"
        "（例如某仪表读数、某部位异响、某指示灯状态）。仅输出问题本身，不超过 60 字。"
    )
    try:
        question = get_llm().completion(
            [{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=100,
        ).strip()
    except Exception as exc:  # noqa: BLE001
        logger.warning("反问生成失败，使用通用反问", extra={"extra_fields": {"error": str(exc)}})
        question = "请补充设备的具体故障表现（如异响、异味、仪表读数、指示灯状态等）。"

    return {
        "clarification_question": question,
        "need_clarification": True,
        "status": "need_clarification",
        "final_result": {
            "entity": entity,
            "method": "clarify",
            "question": question,
            "hint_report": state.get("report") or {},
        },
    }
