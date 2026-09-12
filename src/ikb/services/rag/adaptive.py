from ikb.infrastructure.llm_client import LLMClient
import logging

logger = logging.getLogger(__name__)

async def classify_query(query: str, language: str = "zh") -> str:
    """
    使用轻量 LLM 判断查询是否需要进入检索流程。
    返回: 'simple_qa' | 'need_retrieval'
    """
    llm = LLMClient()  # 可配置为轻量模型，使用默认模型目前也可
    prompt = f"""请判断以下故障诊断查询是否可以直接用常识回答，还是需要查阅设备手册或知识库。
查询：{query}
语言：{language}
如果可以通过常识直接回答（如一般性问题、概念解释），回复 SIMPLE_QA。
如果需要查阅具体设备手册、故障代码表、维修案例，回复 NEED_RETRIEVAL。
仅回复上述两个词之一，不要解释。"""
    messages = [{"role": "user", "content": prompt}]
    try:
        resp = llm.completion(messages, temperature=0, max_tokens=10)
        answer = resp.choices[0].message.content.strip().upper()
        if "SIMPLE_QA" in answer:
            return "simple_qa"
        return "need_retrieval"
    except Exception as e:
        logger.warning(f"Adaptive classifier failed, defaulting to retrieval: {e}")
        return "need_retrieval"

async def generate_simple_answer(query: str, language: str = "zh") -> str:
    """直接调用 LLM 生成一个简单答案，不依赖知识库。"""
    llm = LLMClient()
    prompt = f"""你是一名资深的工业设备售后专家。请根据你的常识和经验回答以下问题。
注意：如果问题涉及具体设备型号参数，请说明需要查询手册，不要编造数据。
问题：{query}
语言：{language}
回答："""
    messages = [{"role": "user", "content": prompt}]
    resp = llm.completion(messages, temperature=0.3, max_tokens=500)
    return resp.choices[0].message.content.strip()