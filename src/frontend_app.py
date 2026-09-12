import streamlit as st
import requests
import json
from datetime import datetime, timedelta, timezone
from jose import jwt

# ---------- 配置 ----------
BACKEND_URL = "http://localhost:8000/api/v1"
JWT_SECRET = "change-me"

def get_token():
    payload = {
        "user_id": "u1",
        "tenant_id": "t1",
        "role": "engineer",
        "exp": datetime.now(timezone.utc) + timedelta(days=365)
    }
    return jwt.encode(payload, JWT_SECRET)

# ---------- 页面设置 ----------
st.set_page_config(page_title="工业知识库诊断助手", layout="wide")
st.title("🔧 工业设备故障诊断助手")

# 侧边栏：知识库管理
with st.sidebar:
    st.header("📚 知识库管理")
    tab = st.radio("功能", ["上传技术文档", "快速分享案例"])

    if tab == "上传技术文档":
        uploaded_file = st.file_uploader(
            "选择 PDF 或图片文件",
            type=["pdf", "png", "jpg", "jpeg"],
            key="doc_uploader"
        )
        if uploaded_file is not None:
            with st.spinner("正在解析文档并建立索引..."):
                files = {"file": (uploaded_file.name, uploaded_file.getvalue(), uploaded_file.type)}
                headers = {"Authorization": f"Bearer {get_token()}"}
                resp = requests.post(f"{BACKEND_URL}/documents/upload", files=files, headers=headers)
                if resp.status_code == 200:
                    data = resp.json().get("data", {})
                    st.success(f"文档已处理，生成 {data.get('chunks_count', 0)} 个知识片段")
                else:
                    st.error("上传失败，请检查文件格式或后端服务")

    elif tab == "快速分享案例":
        with st.form("quick_share_form"):
            fault_id = st.text_input("故障记录 ID")
            summary = st.text_area("经验总结")
            submitted = st.form_submit_button("分享为临时案例")
            if submitted:
                headers = {"Authorization": f"Bearer {get_token()}"}
                resp = requests.post(
                    f"{BACKEND_URL}/cases/quick_share",
                    json={"fault_record_id": fault_id, "summary": summary},
                    headers=headers
                )
                if resp.status_code == 200:
                    st.success("临时案例已发布，可被其他工程师检索")
                else:
                    st.error("分享失败")

# ---------- 主界面：Agent 多轮诊断 ----------
# 初始化会话状态
if "thread_id" not in st.session_state:
    st.session_state.thread_id = None
if "messages" not in st.session_state:
    st.session_state.messages = []
if "awaiting_answer" not in st.session_state:
    st.session_state.awaiting_answer = False
if "risk_pending" not in st.session_state:
    st.session_state.risk_pending = None

# 显示历史消息
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])
        # 如果消息中包含风险确认按钮（状态为 need_risk_confirm）
        if msg.get("risk_info"):
            with st.expander("⚠️ 高风险操作确认"):
                st.warning(msg["risk_info"]["description"])
                user_id = "u1"  # 简化，实际应从用户输入获取
                comment = st.text_input("确认备注", key="risk_comment")
                if st.button("我已了解风险，确认查看"):
                    headers = {"Authorization": f"Bearer {get_token()}"}
                    resp = requests.post(
                        f"{BACKEND_URL}/confirm_high_risk",
                        json={
                            "session_id": st.session_state.thread_id,
                            "user_id": user_id,
                            "comment": comment
                        },
                        headers=headers
                    )
                    if resp.status_code == 200:
                        data = resp.json().get("data", {})
                        result = data.get("result", {})
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": str(result)
                        })
                        st.session_state.risk_pending = None
                        st.rerun()

# 用户输入区
if prompt := st.chat_input("请输入故障现象（例如：注塑机 AH-850 射出单元压力不稳）"):
    # 添加用户消息
    st.session_state.messages.append({"role": "user", "content": prompt})

    headers = {"Authorization": f"Bearer {get_token()}"}

    # 如果当前有等待回答的引导问题，则发送继续请求
    if st.session_state.awaiting_answer:
        with st.spinner("正在分析补充信息..."):
            resp = requests.post(
                f"{BACKEND_URL}/diagnose/agent/continue",
                json={
                    "thread_id": st.session_state.thread_id,
                    "answer": prompt
                },
                headers=headers
            )
            if resp.status_code == 200:
                data = resp.json().get("data", {})
                status = data.get("status")
                question = data.get("question")
                result = data.get("result", {})

                if status == "need_risk_confirm":
                    # 高风险操作：展示确认界面
                    risk_info = result.get("risk", {})
                    st.session_state.awaiting_answer = False
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": "诊断建议可能包含高风险操作",
                        "risk_info": risk_info
                    })
                elif status == "completed":
                    st.session_state.awaiting_answer = False
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": str(result)
                    })
                elif status == "need_clarification":
                    # 新的引导问题
                    st.session_state.awaiting_answer = True
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": f"❓ {question}"
                    })
                else:
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": f"状态异常：{status}"
                    })
                st.rerun()
    else:
        # 新会话：启动 Agent
        with st.spinner("正在诊断..."):
            resp = requests.post(
                f"{BACKEND_URL}/diagnose/agent",
                json={
                    "query": prompt,
                    "thread_id": None  # 新会话
                },
                headers=headers
            )
            if resp.status_code == 200:
                data = resp.json().get("data", {})
                st.session_state.thread_id = data.get("session_id")
                status = data.get("status")
                question = data.get("question")
                result = data.get("result", {})

                if status == "need_clarification":
                    # 需要引导，等待用户输入
                    st.session_state.awaiting_answer = True
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": f"❓ {question}"
                    })
                elif status == "need_risk_confirm":
                    risk_info = result.get("risk", {})
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": "诊断建议可能包含高风险操作",
                        "risk_info": risk_info
                    })
                elif status == "completed":
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": str(result)
                    })
                else:
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": f"状态异常：{status}"
                    })
                st.rerun()
            else:
                st.error("诊断请求失败")