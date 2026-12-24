"""向量检索器模块：基于向量数据库按语义相似度召回文档。
"""
from app.agent.rag.knowledge_base import init_vector
from functools import lru_cache


@lru_cache(maxsize=1)
def get_vector_retriever():
    """获取向量检索器。

    返回：
        结果：变量 vector_retriever 的值。
    """
    vector=init_vector()
    vector_retriever=vector.as_retriever(k=10)
    return vector_retriever