"""RRF（Reciprocal Rank Fusion，倒数排名融合）模块：融合多路检索结果并重新排序。
"""
from langchain.retrievers import EnsembleRetriever
from app.agent.rag.bm25_retriever import get_bm25_retriever
from app.agent.rag.vector_retriever import get_vector_retriever
from functools import lru_cache

@lru_cache(maxsize=1)
def ensemble_retrievers():
    """融合检索器。

    返回：
        结果：变量 ensemble_retriever 的值。
    """
    ensemble_retriever=EnsembleRetriever(
        retrievers=[get_bm25_retriever(),get_vector_retriever()],
        weights=[0.4,0.6]
    )
    return ensemble_retriever

