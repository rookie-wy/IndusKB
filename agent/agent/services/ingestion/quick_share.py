"""临时知识快速发布：维修记录 → tmp_case 向量入库（权重 0.5）+ 24h 浏览计数。

Go 网关负责校验 fault_record、生成 case_id 并写业务台账；agent 只负责
构建案例文本、向量化入库与浏览计数。24h 内被查看 ≥5 次时返回
notify_review=True，由网关决定通知知识工程师。
"""
from __future__ import annotations

from typing import Any, Dict

from agent.core.clients import get_redis
from agent.core.constants import (
    QUICK_SHARE_REVIEW_THRESHOLD,
    QUICK_SHARE_VIEWS_PREFIX,
    QUICK_SHARE_VIEW_TTL,
)
from agent.core.exceptions import ValidationException
from agent.core.logging_config import logger
from agent.services.ingestion.chunking import chunk_text
from agent.services.ingestion.vectorizer import vectorize_chunks


def build_case_text(fault_record: Dict[str, Any], summary: str) -> str:
    return "\n".join(
        [
            f"症状：{fault_record.get('symptoms') or ''}",
            f"诊断：{fault_record.get('diagnosis') or ''}",
            f"解决方案：{fault_record.get('solution') or ''}",
            f"总结：{summary}",
        ]
    )


def quick_share_case(tenant_id: str, case_id: str, fault_record: Dict[str, Any], summary: str) -> dict:
    if not fault_record:
        raise ValidationException("fault_record 不能为空")
    if not (summary or "").strip():
        raise ValidationException("summary 不能为空")

    text = build_case_text(fault_record, summary.strip())
    chunks = chunk_text(text)
    chunks_count = vectorize_chunks(chunks, tenant_id, case_id, chunk_type="tmp_case", weight=0.5)
    register_view_counter(case_id)
    logger.info(
        "临时案例已发布",
        extra={"extra_fields": {"tenant": tenant_id, "case": case_id, "chunks": chunks_count}},
    )
    return {"case_id": case_id, "chunks_count": chunks_count, "status": "published"}


def register_view_counter(case_id: str) -> None:
    get_redis().setex(f"{QUICK_SHARE_VIEWS_PREFIX}{case_id}", QUICK_SHARE_VIEW_TTL, 0)


def increment_view(case_id: str) -> dict:
    """浏览计数 +1；首次创建时补 TTL，防止过期后 INCR 重建出无 TTL 的 key。

    notify_review 仅在**首次**达到阈值时返回 True。
    修复：原先用 `views >= threshold`，第 5 次之后每次浏览都会重复触发审核通知
    （网关会据此反复通知知识工程师），现改为仅在恰好命中阈值时触发一次。
    """
    redis = get_redis()
    key = f"{QUICK_SHARE_VIEWS_PREFIX}{case_id}"
    views = int(redis.incr(key) or 0)
    if views == 1:
        redis.expire(key, QUICK_SHARE_VIEW_TTL)
    return {"views": views, "notify_review": views == QUICK_SHARE_REVIEW_THRESHOLD}
