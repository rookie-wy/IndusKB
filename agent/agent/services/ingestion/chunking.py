"""知识分块：RecursiveCharacterTextSplitter，512/64 字符（继承 v2.2 参数）。"""
from __future__ import annotations

from langchain_text_splitters import RecursiveCharacterTextSplitter

from agent.core.constants import CHUNK_OVERLAP, CHUNK_SEPARATORS, CHUNK_SIZE


def chunk_text(text: str, chunk_size: int = CHUNK_SIZE, chunk_overlap: int = CHUNK_OVERLAP) -> list[str]:
    if not text or not text.strip():
        return []
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=CHUNK_SEPARATORS,
        length_function=len,
    )
    return [c.strip() for c in splitter.split_text(text) if c and c.strip()]
