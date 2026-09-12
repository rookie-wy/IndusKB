from pydantic import BaseModel

class VectorCollectionConfig:
    COLLECTION_KNOWLEDGE_CHUNKS = "knowledge_chunks"
    COLLECTION_MULTIMODAL_IMAGES = "multimodal_images"
    VECTOR_DIM = 1024  # BGE-M3 default
    METADATA_FIELDS = ["tenant_id", "document_id", "chunk_type", "device_model", "language", "page_number"]