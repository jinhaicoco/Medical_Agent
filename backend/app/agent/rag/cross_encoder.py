"""交叉编码器（Cross-Encoder）重排模块：对召回结果按相关性重新打分排序。
"""
from pathlib import Path
from functools import lru_cache
from langchain.retrievers import ContextualCompressionRetriever

from langchain.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from app.config.config import settings
from app.agent.rag.rrf import ensemble_retrievers


@lru_cache(maxsize=1)
def reranker(rerank_path=settings.rerank_path):
    """重排器。

    参数：
        rerank_path：重排路径。

    返回：
        结果：变量 rerank 的值。

    异常：
        FileNotFoundError：rerank模型是空的，请检查路径是否正确。
    """
    path = Path(rerank_path)
    if not path.exists():
        raise FileNotFoundError('rerank模型是空的，请检查路径是否正确')

    cross_encoder=HuggingFaceCrossEncoder(model_name=str(rerank_path))
    rerank=CrossEncoderReranker(model=cross_encoder,top_n=5)
    return rerank

@lru_cache(maxsize=1)
def preprocess_retriever(rerank_path=settings.rerank_path):
    """预处理检索器。

    参数：
        rerank_path：重排路径。

    返回：
        结果：变量 compression_retriever 的值。
    """
    rerank=reranker(rerank_path)
    compression_retriever = ContextualCompressionRetriever(base_compressor=rerank, base_retriever=ensemble_retrievers())
    return compression_retriever
