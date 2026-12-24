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

    功能说明：重排器。

    参数：
        rerank_path：重排路径。

    返回：
        返回处理结果。

    异常：
        FileNotFoundError：出现该错误时抛出，具体条件见函数内 raise 语句。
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

    功能说明：预处理检索器。

    参数：
        rerank_path：重排路径。

    返回：
        返回处理结果。
    """
    rerank=reranker(rerank_path)
    compression_retriever = ContextualCompressionRetriever(base_compressor=rerank, base_retriever=ensemble_retrievers())
    return compression_retriever
