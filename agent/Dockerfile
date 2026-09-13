# IndusKB Python Agent 服务
# 说明：本镜像不含 PaddleOCR/MinerU 等重型 OCR 依赖（对应 pyproject [ocr] extra），
# 扫描件 OCR 环节将自动降级；如需完整 OCR 能力请基于此镜像追加安装。
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/data/agent-data/hf

WORKDIR /srv

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY agent ./agent
COPY main.py ./

# 运行时数据目录（上传文件、HF 模型缓存；与 backend 共享卷）
RUN mkdir -p /data/agent-data
VOLUME ["/data/agent-data"]

EXPOSE 8100
CMD ["uvicorn", "agent.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8100"]
