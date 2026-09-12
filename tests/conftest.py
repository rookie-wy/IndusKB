import pytest
from unittest.mock import MagicMock, patch

@pytest.fixture
def mock_llm_client():
    with patch('ikb.infrastructure.llm_client.LLMClient') as mock:
        instance = mock.return_value
        instance.completion.return_value = MagicMock(
            choices=[MagicMock(message=MagicMock(content='{"device_model":"AH-850","symptoms":["压力不稳"],"normalized_text":"注塑机射出单元压力不稳"}}'))]
        )
        yield instance

@pytest.fixture
def mock_db_session():
    with patch('ikb.db.session.get_db') as mock_get_db:
        mock_conn = MagicMock()
        mock_get_db.return_value.__enter__.return_value = mock_conn
        yield mock_conn

@pytest.fixture
def mock_redis():
    with patch('ikb.infrastructure.redis_client.get_redis') as mock_redis:
        yield mock_redis.return_value

@pytest.fixture
def mock_chroma():
    with patch('ikb.infrastructure.chroma_client.get_collection') as mock_col:
        mock_col.return_value.query.return_value = {
            'documents': [['chunk1']],
            'metadatas': [[{'tenant_id': 't1', 'document_id': 'doc1'}]],
            'distances': [[0.2]]
        }
        mock_col.return_value.get.return_value = {
            'documents': ['doc1', 'doc2'],
            'metadatas': [{'tenant_id': 't1'}, {'tenant_id': 't1'}]
        }
        yield mock_col.return_value