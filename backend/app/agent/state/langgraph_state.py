"""LangGraph 工作流状态定义：描述对话过程中在节点之间传递的共享状态结构。
"""
from typing_extensions import TypedDict, Annotated
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

class State(TypedDict):
    # 必须用 add_messages reducer，节点返回的消息才会追加而不是整体覆盖
    """状态类：状态。"""
    messages: Annotated[list[AnyMessage], add_messages]
    rewrite_content: str       # 【必须】rewrite节点写入
    knowledge_content: str     # 【必须】knowledge_retrieval写入
    knowledge_sources: list     # 本轮检索命中的资料标题列表（用于结论来源标注）
    user_info: str
    username: str
