"""uvicorn 入口：uvicorn agent.api.app:create_app --factory --port 8100"""
from agent.api.app import create_app

app = create_app()
