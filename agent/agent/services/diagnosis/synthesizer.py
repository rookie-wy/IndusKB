"""结构化诊断报告：LLM 生成 possible_causes/steps/spare_parts/references，失败回退启发式解析。

这是 v3.0 新增能力，取代 v2.2「diagnosis = 上下文原文拼接」的做法，
使 /diagnose 响应中的 possible_causes / spare_parts / references 不再恒为空。
"""
from __future__ import annotations

import re
from typing import Any, Dict, List

from pydantic import BaseModel, Field

from agent.core.clients import get_llm
from agent.core.logging_config import logger

_SYSTEM_PROMPT = (
    "你是工业设备售后诊断专家。基于给定的故障描述与知识库上下文，输出 JSON 诊断报告，字段：\n"
    'summary(一句话结论)、possible_causes(数组，每项 {cause, probability("高"|"中"|"低"), steps(排查步骤数组)}),\n'
    "spare_parts(可能需要的备件数组，字符串)、references(出处数组，如「手册P3-22」或知识块标题)。\n"
    "仅依据上下文内容，不得编造。只输出 JSON。"
)


class PossibleCause(BaseModel):
    cause: str
    probability: str = "中"
    steps: List[str] = Field(default_factory=list)


class DiagnosisReport(BaseModel):
    summary: str = ""
    possible_causes: List[PossibleCause] = Field(default_factory=list)
    steps: List[str] = Field(default_factory=list)   # 未归属到具体原因的通用排查步骤
    spare_parts: List[str] = Field(default_factory=list)
    references: List[str] = Field(default_factory=list)


def _heuristic_report(query: str, context: str) -> DiagnosisReport:
    """LLM 不可用时的确定性兜底：按行切分上下文，关键词归类。"""
    lines = [ln.strip() for ln in (context or "").splitlines() if ln.strip()]
    causes: List[PossibleCause] = []
    steps: List[str] = []
    refs: List[str] = []
    for line in lines:
        if re.search(r"手册|图|P\d|章节|页", line) and len(line) < 60:
            refs.append(line)
        elif re.search(r"检查|测量|更换|测试|观察|清洁|紧固|校准|重启", line):
            steps.append(line)
        else:
            causes.append(PossibleCause(cause=line[:100], probability="中"))
    if not causes and lines:
        causes = [PossibleCause(cause=lines[0][:100], probability="中")]
    return DiagnosisReport(
        summary=f"基于知识库检索，针对「{query[:40]}」的候选原因与排查建议如下。",
        possible_causes=causes[:5],
        steps=steps[:8],
        spare_parts=[],
        references=refs[:5],
    )


def _report_to_dict(report: DiagnosisReport) -> Dict[str, Any]:
    data = report.model_dump()
    return {
        "summary": data["summary"],
        "possible_causes": data["possible_causes"],
        "steps": [*data["steps"], *[s for c in data["possible_causes"] for s in c["steps"]]],
        "spare_parts": data["spare_parts"],
        "references": data["references"],
    }


def synthesize_diagnosis(query: str, context: str, entity: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """返回统一形状的诊断报告 dict（含扁平化 steps 便于前端直接渲染）。"""
    device_hint = (entity or {}).get("device_model") or ""
    user_prompt = f"故障描述：{query}\n设备型号：{device_hint}\n\n知识库上下文：\n{context[:3000]}"
    try:
        raw = get_llm().completion(
            [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            max_tokens=800,
            response_format={"type": "json_object"},
        )
        report = DiagnosisReport.model_validate_json(raw)
        if not report.possible_causes:
            raise ValueError("LLM 未给出可能原因")
        return _report_to_dict(report)
    except Exception as exc:  # noqa: BLE001 —— 报告生成必须尽力返回
        logger.warning("结构化诊断生成失败，使用启发式兜底", extra={"extra_fields": {"error": str(exc)}})
        return _report_to_dict(_heuristic_report(query, context))
