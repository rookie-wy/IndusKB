from langchain.text_splitter import RecursiveCharacterTextSplitter

def chunk_text(text: str, chunk_size=512, chunk_overlap=64) -> list[str]:
    """
    使用递归字符分割器将文本分割为重叠块。
    按照段落/标题层级优先分割，避免截断表格。
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", "。", ".", " ", ""],
        length_function=len,
    )
    return splitter.split_text(text)