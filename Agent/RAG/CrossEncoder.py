from pathlib import Path
from functools import lru_cache
from langchain_classic.retrievers import ContextualCompressionRetriever
from langchain_classic.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from config.config import settings
from Agent.RAG.RRF import ensemble_retrievers


@lru_cache(maxsize=1)
def reranker(rerank_path=settings.rerank_path):
    path = Path(rerank_path)
    if not path.exists():
        raise FileNotFoundError('rerank模型是空的，请检查路径是否正确')

    cross_encoder=HuggingFaceCrossEncoder(model_name=str(rerank_path))
    rerank=CrossEncoderReranker(model=cross_encoder,top_n=5)
    return rerank
@lru_cache(maxsize=1)
def preprocess_retriever(rerank_path=settings.rerank_path):
    rerank=reranker(rerank_path)
    compression_retriever = ContextualCompressionRetriever(base_compressor=rerank, base_retriever=ensemble_retrievers())
    return compression_retriever
