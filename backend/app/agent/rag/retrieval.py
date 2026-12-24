"""检索编排模块：整合向量检索、BM25 与重排，对外提供统一的知识检索入口。
"""
import logging
from collections import OrderedDict
from pathlib import Path

from app.agent.state.langgraph_state import State
from app.agent.model.llm import rewrite_llm
from langchain_core.prompts import MessagesPlaceholder,ChatPromptTemplate
from app.agent.rag.cross_encoder import preprocess_retriever
from app.config.config import settings

logger = logging.getLogger(__name__)

def rewrite(state: State):
    # 取出除当前用户消息外的历史消息，最多保留10条
    """改写。

    参数：
        state (State)：状态。

    返回：
        dict：包含 rewrite_content 字段的字典。
    """
    llm_memory = state["messages"][:-1][-10:]
    user_input=state['messages'][-1]
    if hasattr(user_input,"content"):
        user_input=user_input.content
    else:
        user_input=str(user_input)
    rewrite_prompt = ChatPromptTemplate([
        ("system",
         "你是一个查询重写助手。你的唯一任务是把对话中最后一条用户消息改写成一句"
         "语义完整、适合检索的独立问题。\n"
         "规则：\n"
         "1. 把代词（它、他、这个、那个等）替换成对话历史中明确指代的事物；\n"
         "2. 修正错别字和语义不通顺的地方；\n"
         "3. 保持原意，不要添加新信息，不要回答问题；\n"
         "4. 只输出重写后的那一句话，不要任何解释、前缀或引号。"
         "{user_input}是你需要重写的内容"),
        MessagesPlaceholder(variable_name="llm_memory"),
    ])
    lst_pmt = rewrite_prompt.format_messages(user_input=user_input,llm_memory=llm_memory)
    resp = rewrite_llm.invoke(lst_pmt)
    result = resp.content.strip()
    logger.debug("查询改写结果：%s", result)
    return {"rewrite_content": result}

def _source_title(metadata: dict) -> str:
    """从文档元数据提取可读的资料标题（去掉路径和扩展名）。

    参数：
        metadata (dict)：向量/BM25 检索返回的文档元数据。

    返回：
        str：资料标题，无法识别时返回“未命名资料”。
    """
    source = (metadata or {}).get("source") or (metadata or {}).get("title") or ""
    name = Path(str(source)).stem.strip()
    return name or "未命名资料"


def knowledge_retrieval(state: State):
    """知识库检索并按资料归并片段，返回带编号的参考资料和来源列表。

    参数：
        state (State)：LangGraph 共享状态。

    返回：
        dict：包含 knowledge_content（带【资料N：标题】编号的参考资料文本）
        与 knowledge_sources（[{index, title}]）的字典。
    """
    # 使用get兜底，rewrite_content不存在时自动取原始用户query，避免KeyError
    lst_message = state.get('rewrite_content', state["messages"][-1].content)
    retrieval = preprocess_retriever(rerank_path=settings.rerank_path)
    resp = retrieval.invoke(lst_message)

    # 同一篇文档可能命中多个片段，归并到同一标题下，并保持首次命中的顺序。
    grouped = OrderedDict()
    for doc in resp:
        title = _source_title(getattr(doc, "metadata", {}) or {})
        content = str(getattr(doc, "page_content", "") or "").strip()
        if content:
            grouped.setdefault(title, []).append(content)

    sources = []
    parts = []
    for index, (title, contents) in enumerate(grouped.items(), start=1):
        sources.append({"index": index, "title": title})
        parts.append(f"【资料{index}：{title}】\n" + "\n".join(contents))

    return {
        "knowledge_content": "\n\n".join(parts),
        "knowledge_sources": sources,
    }
