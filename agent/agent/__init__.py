"""agent 包初始化：必须在任何重型依赖（litellm/huggingface_hub）导入之前
根据 HF_LOCAL_FILES_ONLY 决定离线模式，否则 transformers/hub 的常量在 import 时
已固化，进程内再设置环境变量无效（FlagEmbedding 加载会联网导致离线部署失败）。"""
import os as _os

if _os.environ.get("HF_LOCAL_FILES_ONLY", "").lower() in ("1", "true", "yes"):
    _os.environ.setdefault("HF_HUB_OFFLINE", "1")
    _os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
