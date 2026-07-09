import logging
from FlagEmbedding import FlagReranker

logger = logging.getLogger(__name__)
_reranker = None

def get_reranker():
    global _reranker
    if _reranker is None:
        try:
            _reranker = FlagReranker('BAAI/bge-reranker-v2-m3', use_fp16=True, device='cpu')
            logger.info("Reranker loaded")
        except Exception as e:
            logger.error(f"Failed to load reranker: {e}")
            _reranker = None
    return _reranker

def rerank(query: str, documents: list) -> list:
    model = get_reranker()
    if model is None:
        return [0.0] * len(documents)
    pairs = [[query, doc] for doc in documents]
    try:
        return model.compute_score(pairs)
    except Exception as e:
        logger.error(f"Rerank failed: {e}")
        return [0.0] * len(documents)