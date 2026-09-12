import pytest
from unittest.mock import MagicMock
from ikb.services.rag.adaptive import classify_query

@pytest.mark.asyncio
async def test_classify_retrieval(mock_llm_client):
    mock_llm_client.completion.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content='NEED_RETRIEVAL'))]
    )
    result = await classify_query("AH-850故障代码E-107")
    assert result == "need_retrieval"

@pytest.mark.asyncio
async def test_classify_simple_qa(mock_llm_client):
    mock_llm_client.completion.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content='SIMPLE_QA'))]
    )
    result = await classify_query("什么是注塑机？")
    assert result == "simple_qa"