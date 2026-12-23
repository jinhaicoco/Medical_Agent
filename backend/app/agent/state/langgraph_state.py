from typing_extensions import TypedDict, Annotated
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

class State(TypedDict):
    # 必须用 add_messages reducer，节点返回的消息才会追加而不是整体覆盖
    messages: Annotated[list[AnyMessage], add_messages]
    rewrite_content: str       # 【必须】rewrite节点写入
    knowledge_content: str     # 【必须】knowledge_retrieval写入
    user_info: str
    username: str
