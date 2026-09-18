from langchain_classic.retrievers import EnsembleRetriever
from Agent.RAG.BM25Retriever import get_bm25_retriever
from Agent.RAG.VectorRetriever import get_vector_retriever
from functools import lru_cache

@lru_cache(maxsize=1)
def ensemble_retrievers():
    ensemble_retriever=EnsembleRetriever(
        retrievers=[get_bm25_retriever(),get_vector_retriever()],
        weights=[0.4,0.6]
    )
    return ensemble_retriever



