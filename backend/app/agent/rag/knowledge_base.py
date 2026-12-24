"""知识库加载与切分模块：读取医学知识文档并切分为可检索的文本块。
"""
import logging
from pathlib import Path
from langchain_community.document_loaders import Docx2txtLoader,DirectoryLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface.embeddings import HuggingFaceEmbeddings
from langchain_chroma import Chroma
from app.config.config import settings, APP_DIR
from functools import lru_cache

logger = logging.getLogger(__name__)

@lru_cache(maxsize=1)
def init_document(doc_path=str(APP_DIR / "agent" / "knowledge_base")):
    """初始化文档。

    参数：
        doc_path：doc路径。

    返回：
        结果：变量 doc 的值。

    异常：
        FileNotFoundError。
        ValueError：知识库文档是空的。
    """
    doc_path=Path(doc_path)
    if not doc_path.exists():
        raise FileNotFoundError(doc_path)
    loader = DirectoryLoader(path=str(doc_path),glob="**/*.docx",loader_cls=Docx2txtLoader)
    doc=loader.load()
    if not doc:
        raise ValueError("知识库文档是空的")
    return doc


def cut_chunks(doc):
    """切分chunks。

    参数：
        doc：参数 doc。

    返回：
        结果：变量 chunks 的值。
    """
    spliter=RecursiveCharacterTextSplitter(
        chunk_size=750,chunk_overlap=150)
    chunks=spliter.split_documents(documents=doc)
    return chunks

@lru_cache(maxsize=1)
def init_embedding():
    """初始化嵌入。

    返回：
        结果：变量 embedding 的值。

    异常：
        FileNotFoundError。
    """
    embedding_path=str(APP_DIR/"agent"/"embedding_models"/"BAAI"/'bge-base-zh-v1___5')
    embedding_path=Path(embedding_path)
    if not embedding_path.exists():
        raise FileNotFoundError(embedding_path)
    embedding=HuggingFaceEmbeddings(model_name = str(embedding_path),
                                    model_kwargs = {"device": "cpu"},
                                    encode_kwargs = {"normalize_embeddings": True})
    return embedding

def init_vector():
    """初始化向量。

    返回：
        结果：变量 vector 的值。

    异常：
        RuntimeError：已有向量库无法加载，未执行自动删除。
        RuntimeError：运行环境或状态异常时抛出。
    """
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
        except Exception as exc:
            # 加载失败可能是模型路径、权限或文件损坏，不能自动删除已有知识库。
            logger.exception("已有向量库加载失败，请检查配置或备份后人工重建")
            raise RuntimeError("已有向量库无法加载，未执行自动删除") from exc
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

