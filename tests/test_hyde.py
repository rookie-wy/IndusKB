import pytest
from unittest.mock import MagicMock
from ikb.services.rag.hyde import hyde_rewrite

@pytest.mark.asyncio
async def test_hyde_success(mock_llm_client):
    mock_llm_client.completion.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content='理想文档片段：压力不稳常见原因...'))]
    )
    result = await hyde_rewrite("压力不稳", "AH-850")
    assert "压力不稳" in result