import asyncio
import uuid
import time

from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph,START,END
from langchain_core.prompts import MessagesPlaceholder
from langgraph.checkpoint.memory import MemorySaver
from Agent.State.langgraph_State import State
from Agent.model.LLM import llm
from Agent.RAG.Retrieval import rewrite,knowledge_retrieval
from langchain_core.messages import HumanMessage,AIMessage
from DB.define_db import UserChat,User,AsyncSessionLocal


def llm_call(state: State):
    knowledge_content = state["knowledge_content"]
    lst_msg = state["messages"]
    user_info = state["user_info"]

    system_prompt = ChatPromptTemplate([
        ("system",
         "你是一名医疗领域的专家，负责解答用户的问题。\n"
         "请严格根据下面提供的【参考资料】来回答，不要编造资料中没有的内容。\n"
         "如果参考资料中没有相关信息，请如实说'根据现有资料无法确定'，"
         "并建议用户咨询主治医生。\n\n"
         "【用户基本信息】\n"
         f"{user_info}"
         "【参考资料】\n"
         f"{knowledge_content}"),
        MessagesPlaceholder(variable_name="lst_msg"),
    ])

    lst_prompt = system_prompt.format_messages(lst_msg=lst_msg)
    resp = llm.invoke(lst_prompt)
    return {"messages": [AIMessage(resp.content)]}



graph_state=StateGraph(State)

graph_state.add_node('llm_call',llm_call)
graph_state.add_node('rewrite',rewrite)
graph_state.add_node('knowledge_retrieval',knowledge_retrieval)
graph_state.add_edge(START,'rewrite')
graph_state.add_edge('rewrite','knowledge_retrieval')
graph_state.add_edge('knowledge_retrieval','llm_call')
graph_state.add_edge('llm_call',END)

memory=MemorySaver()
graph_app=graph_state.compile(checkpointer=memory)

async def main():
    thread_id= str(uuid.uuid4())
    config={
        "configurable":{'thread_id':thread_id}
    }
    user_id=input('请输入你的uer_id:')
    async with AsyncSessionLocal() as session:
        user = await session.get(User, user_id)
        if not user:
            raise ValueError('user表是空的')
        if user.gender==1:
            user_gender='男'
        else:
            user_gender='女'
        user_info = (f'用户的姓名:{user.username}，'
                     f'用户的年龄:{user.age},'
                     f'用户的性别:{user_gender}')
        print(user_info)

    while True:
        user_input=input('请输入你的内容：').strip()
        if user_input=='exit':
            break
        if user_input=='':
            continue

        star_time=time.perf_counter()
        resp=await graph_app.ainvoke(input={'messages':[HumanMessage(user_input)],'user_info':user_info},config=config)
        result=resp['messages'][-1].content
        print(result)
        async with AsyncSessionLocal() as session:
            new_chat=UserChat(username=user.username,
                              thread_id=thread_id,
                              user_input=user_input,
                              chat_content=result)
            session.add(new_chat)
            await session.commit()
            await session.refresh(new_chat)
        end_time=time.perf_counter()
        print(f'langgraph整个流程运转所耗费的时间:{end_time-star_time:.3f}s')

if __name__ == '__main__':
    asyncio.get_event_loop().run_until_complete(main())






