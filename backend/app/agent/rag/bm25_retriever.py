from langchain_community.retrievers import BM25Retriever
from app.agent.rag.knowledge_base import cut_chunks,init_document
import jieba
from functools import lru_cache

def chinese_preprocess(document:str):
    return list(jieba.cut(document))

@lru_cache(maxsize=1)
def get_bm25_retriever():
    doc=init_document()
    chunks=cut_chunks(doc)
    bm25_retriever=BM25Retriever.from_documents(documents=chunks,k=10,preprocess_func=chinese_preprocess)
    return bm25_retriever

