import logging
import shutil
from pathlib import Path
from langchain_community.document_loaders import Docx2txtLoader,DirectoryLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface.embeddings import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from config.config import settings,_base_dir
from functools import lru_cache

logger = logging.getLogger(__name__)

@lru_cache(maxsize=1)
def init_document(doc_path=str(_base_dir/"Agent"/"知识库文档")):
    doc_path=Path(doc_path)
    if not doc_path.exists():
        raise FileNotFoundError(doc_path)
    loader = DirectoryLoader(path=str(doc_path),glob="**/*.docx",loader_cls=Docx2txtLoader)
    doc=loader.load()
    if not doc:
        raise ValueError("知识库文档是空的")
    return doc


def cut_chunks(doc):
    spliter=RecursiveCharacterTextSplitter(
        chunk_size=750,chunk_overlap=150)
    chunks=spliter.split_documents(documents=doc)
    return chunks

@lru_cache(maxsize=1)
def init_embedding():
    embedding_path=str(_base_dir/"Agent"/"embedding_models"/"bge-base-zh-v1.5")
    embedding_path=Path(embedding_path)
    if not embedding_path.exists():
        raise FileNotFoundError(embedding_path)
    embedding=HuggingFaceEmbeddings(model_name = str(embedding_path),
                                    model_kwargs = {"device": "cpu"},
                                    encode_kwargs = {"normalize_embeddings": True})
    return embedding

def init_vector():
    db_file=Path(settings.vector_dir)/"chroma.sqlite3"
    embedding=init_embedding()
    if db_file.exists():
        try:
            logger.info("检测到已有向量库，尝试加载")
            vector=Chroma(
                persist_directory=settings.vector_dir,
                embedding_function=embedding,
                collection_metadata={"hnsw:sync_threshold": 10000}
            )
            vector._collection.count()
            logger.info("加载成功")
            return vector
        except Exception as e:
            logger.warning(f"加载失败: {e}，重新建库")
            shutil.rmtree(settings.vector_dir, ignore_errors=True)
            Path(settings.vector_dir).mkdir(parents=True, exist_ok=True)
    logger.info("开始建建向量库")
    doc=init_document()
    chunks=cut_chunks(doc)
    vector=Chroma(
        embedding_function=embedding,
        persist_directory=settings.vector_dir,
        collection_metadata={"hnsw:sync_threshold": 10000}
    )
    BATCH_SIZE=500
    total=len(chunks)
    for i in range(0,total,BATCH_SIZE):
        batch=chunks[i:min(i+BATCH_SIZE,total)]
        vector.add_documents(batch)
        logger.info(f"已写入 {min(i + BATCH_SIZE, total)}/{total}")

    logger.info(f"向量库构建完成，共 {total} 条")
    return vector



