"""BM25 关键词检索器模块：基于词频构建稀疏检索，用于混合检索中的关键词召回。
"""
from langchain_community.retrievers import BM25Retriever
from app.agent.rag.knowledge_base import cut_chunks,init_document
import jieba
from functools import lru_cache

def chinese_preprocess(document:str):
    """chinese预处理。

    参数：
        document (str)：文档。

    返回：
        list：由可迭代对象转换得到的列表。
    """
    return list(jieba.cut(document))

@lru_cache(maxsize=1)
def get_bm25_retriever():
    """获取BM25检索器。

    返回：
        结果：变量 bm25_retriever 的值。
    """
    doc=init_document()
    chunks=cut_chunks(doc)
    bm25_retriever=BM25Retriever.from_documents(documents=chunks,k=10,preprocess_func=chinese_preprocess)
    return bm25_retriever
