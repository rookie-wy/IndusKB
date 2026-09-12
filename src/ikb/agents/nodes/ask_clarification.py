import logging
from ikb.agents.state import DiagnoseState
from ikb.infrastructure.llm_client import LLMClient

logger = logging.getLogger(__name__)

async def ask_clarification_node(state: DiagnoseState) -> DiagnoseState:
    """
    若用户已提供答案，则将答案合并到原查询，并重置标志以便重新检索；
    否则生成反问问题，设置 need_clarification=True，让图暂停等待外部输入。
    """
    user_answer = state.get("user_answer")
    if user_answer:
        # 已有回答，将回答附加到原始查询中，以便下一轮实体提取重新处理
        new_query = f"{state['query']}。补充信息：{user_answer}"
        return {
            **state,
            "query": new_query,
            "need_clarification": False,
            "user_answer": None,  # 清除，防止重复使用
        }

    # 生成反问问题
    entity = state.get("fault_entity", {})
    context = state.get("context", "")
    llm = LLMClient()
    prompt = f"""设备型号：{entity.get('device_model', '未知')}
故障现象：{entity.get('symptoms', [])}
当前检索结果：{context[:500]}
你需要提出一个具体的问题来缩小故障原因范围。仅输出问题本身。"""
    messages = [{"role": "user", "content": prompt}]
    resp = llm.completion(messages, max_tokens=100)
    question = resp.choices[0].message.content.strip()

    return {
        **state,
        "clarification_question": question,
        "clarification_round": state.get("clarification_round", 0) + 1,
        "need_clarification": True,
        "user_answer": None,
    }