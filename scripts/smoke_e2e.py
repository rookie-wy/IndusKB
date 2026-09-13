# -*- coding: utf-8 -*-
"""IndusKB 端到端冒烟测试（对真实运行的全栈：backend:8000 + agent:8100 + mysql/redis/chroma）。"""
import io
import json
import sys
import time

import httpx

sys.stdout.reconfigure(encoding="utf-8")
BASE = "http://127.0.0.1:8000/api/v1"
AGENT = "http://127.0.0.1:8100/internal"
TOKEN = open(r"D:\PythonProject\PythonProject3\data\token.txt", encoding="utf-8").read().strip()
H = {"Authorization": f"Bearer {TOKEN}"}

passed, failed = [], []


def check(name, cond, detail=""):
    (passed if cond else failed).append(name)
    print(("PASS" if cond else "FAIL"), name, detail)


client = httpx.Client(timeout=600)

# 4) 文档上传 → 解析 → 分块 → 向量化（BGE-M3 本地加载）
run_tag = str(int(time.time()))
doc_content = ("[run:" + run_tag + "]\n" + (
    "AH-850 注塑机维护手册（冒烟测试文档）\n\n"
    "液压系统：射出单元压力不稳的排查步骤：\n"
    "1. 检查液压表读数是否在 50-70bar 范围。\n"
    "2. 检查溢流阀是否卡滞，必要时清洗阀芯。\n"
    "3. 检查油泵磨损情况，出油口压力低于 45bar 时更换油泵总成（备件编码 AH850-P01）。\n\n"
    "电气系统：E-107 报警表示冷却水流量不足。检查冷却水泵运转状态，清洗滤网。\n"
    "温控异常时检查热电偶接线。严禁在带电操作时拆卸安全装置。\n"
)) * 6
files = {"file": ("smoke_manual.txt", io.BytesIO(doc_content.encode("utf-8")), "text/plain")}
t0 = time.time()
r = client.post(f"{BASE}/documents/upload", headers=H, files=files)
elapsed = time.time() - t0
check("document upload + vectorize", r.status_code == 200 and r.json()["data"]["status"] == "success",
      f"({elapsed:.1f}s) {r.json()['data'] if r.status_code == 200 else r.text[:200]}")
upload_data = r.json()["data"]

# 重复上传 → duplicate 检测
r = client.post(f"{BASE}/documents/upload", headers=H,
                files={"file": ("smoke_manual.txt", io.BytesIO(doc_content.encode("utf-8")), "text/plain")})
check("duplicate detection", r.json()["data"]["status"] == "duplicate", str(r.json()["data"]))

r = client.get(f"{BASE}/documents", headers=H)
check("documents list", r.status_code == 200 and len(r.json()["data"]["items"]) >= 1, "")

# 8) 直接检索验证：稠密 + 稀疏（真实 Chroma + BGE-M3 + BM25）
import sys as _sys
_sys.path.insert(0, r"D:\PythonProject\PythonProject3\agent")
from agent.services.rag.dense_retrieval import dense_retrieve  # noqa: E402
from agent.services.rag.sparse_retrieval import sparse_retrieve, invalidate_index  # noqa: E402

invalidate_index()
dense = dense_retrieve("冷却水流量不足 E-107 报警如何处理", "default")
sparse = sparse_retrieve("油泵磨损 更换", "default")
check("dense retrieval (BGE-M3+Chroma cosine)", len(dense) > 0 and dense[0].score > 0.5,
      f"top={round(dense[0].score, 3) if dense else 'none'}")
check("sparse retrieval (jieba BM25)", len(sparse) > 0, f"hits={len(sparse)}")
tenant_hits = all(d.metadata.get("tenant_id") == "default" for d in dense)
check("tenant isolation in results", tenant_hits, "")

# 6) 维修记录 + 快速分享（无 LLM 依赖，可全链路验证）
r = client.post(f"{BASE}/fault-records", headers=H, json={
    "fault_code": "E-107", "symptoms": "注塑机 AH-850 冷却水流量不足报警",
    "diagnosis": "冷却水泵停转", "solution": "更换冷却水泵并清洗滤网",
    "parts_used": [{"code": "AH850-CW02", "name": "冷却水泵"}],
})
check("fault record create", r.status_code == 200, str(r.json()["data"])[:120] if r.status_code == 200 else r.text[:200])
fault_id = r.json()["data"]["id"]

r = client.post(f"{BASE}/cases/quick-share", headers=H, json={
    "fault_record_id": fault_id, "summary": "冷却水泵停转导致 E-107，更换水泵后恢复正常"})
check("case quick-share", r.status_code == 200 and r.json()["data"]["status"] == "published",
      str(r.json()["data"])[:120] if r.status_code == 200 else r.text[:200])
case_id = r.json()["data"]["case_id"]

# 7) 浏览计数：第 5 次触发审核通知
notify = False
for i in range(1, 6):
    r = client.post(f"{AGENT}/cases/view", headers={"X-Internal-Token": "dev-internal-token"},
                    json={"case_id": case_id})
    notify = r.json()["data"]["notify_review"]
check("view counter triggers review at 5", notify, "views=5 -> notify_review=True")

# 9) 诊断 LLM 错误路径（无 API Key：应返回 502/50002/50003 而非崩溃或吞错）
r = client.post(f"{BASE}/diagnose/agent", headers=H, json={"query": "AH-850 压力不稳"})
data = r.json()
check("diagnose graceful error without LLM key",
      r.status_code in (500, 502) and data.get("code") in (50002, 50003),
      f"http={r.status_code} code={data.get('code')} msg={data.get('message', '')[:80]}")

# 10) 统计
r = client.get(f"{BASE}/stats", headers=H)
check("stats", r.status_code == 200 and r.json()["data"]["documents"] >= 1, str(r.json()["data"]))

# 会话审计：无需 LLM 的会话查询
r = client.get(f"{BASE}/high-risk/audit", headers=H)
check("audit list (admin)", r.status_code == 200, "")

print(f"\n===== SMOKE RESULT: {len(passed)} passed, {len(failed)} failed =====")
if failed:
    print("failed:", failed)
    sys.exit(1)
