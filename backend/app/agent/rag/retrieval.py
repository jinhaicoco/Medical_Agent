"""检索编排模块：整合向量检索、BM25 与重排，对外提供统一的知识检索入口。
"""
import logging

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

def knowledge_retrieval(state:State):
    # 使用get兜底，rewrite_content不存在时自动取原始用户query，避免KeyError
    """知识库检索。

    参数：
        state (State)：状态。

    返回：
        dict：包含 knowledge_content 字段的字典。
    """
    lst_message = state.get('rewrite_content', state["messages"][-1].content)
    retrieval=preprocess_retriever(rerank_path=settings.rerank_path)
    resp=retrieval.invoke(lst_message)
    result=''.join(i.page_content for i in resp)
    return {'knowledge_content':result}
