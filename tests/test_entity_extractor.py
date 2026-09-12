import pytest
from ikb.services.parsing.entity_extractor import extract_fault_entity

@pytest.mark.asyncio
async def test_extract_entity_success(mock_llm_client):
    entity = await extract_fault_entity("注塑机AH-850压力不稳")
    assert entity.device_model == "AH-850"
    assert "压力不稳" in entity.symptoms

@pytest.mark.asyncio
async def test_extract_entity_invalid_response(mock_llm_client):
    # 模拟返回无效 JSON，重试后仍失败
    mock_llm_client.completion.return_value.choices[0].message.content = 'invalid'
    with pytest.raises(ValueError):
        await extract_fault_entity("test")