from langchain.retrievers import EnsembleRetriever
from app.agent.rag.bm25_retriever import get_bm25_retriever
from app.agent.rag.vector_retriever import get_vector_retriever
from functools import lru_cache

@lru_cache(maxsize=1)
def ensemble_retrievers():
    ensemble_retriever=EnsembleRetriever(
        retrievers=[get_bm25_retriever(),get_vector_retriever()],
        weights=[0.4,0.6]
    )
    return ensemble_retriever



