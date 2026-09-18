from typing import TypedDict, Annotated
from langgraph.graph import add_messages

class State(TypedDict):
    messages:Annotated[list,add_messages]
    search_knowledge:bool
    knowledge_content:str
    rewrite_content:str
    user_info:str
