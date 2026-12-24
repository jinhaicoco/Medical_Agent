"""智能体对话工作流模块：基于 LangGraph 编排意图识别、知识检索、工具调用与回复生成等节点。
"""
import asyncio
import logging
import uuid
import time

from sqlalchemy import select
# 数据库查询函数导入
from app.db.repositories.medicine import query_medicine
from app.db.repositories.glucose import query_glucose
from app.db.repositories.diet import query_diet
from app.db.repositories.sport import query_sport
from langchain_core.tools import tool, InjectedToolArg
from langchain_core.runnables import RunnableConfig
from typing_extensions import Annotated
from langchain_core.messages import ToolMessage
# -------------------------- LangGraph相关导入 --------------------------
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, START, END
from langchain_core.prompts import MessagesPlaceholder
from langgraph.checkpoint.memory import MemorySaver
from langgraph.prebuilt import ToolNode
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from app.agent.state.langgraph_state import State
from app.agent.model.llm import llm
from app.agent.rag.retrieval import rewrite, knowledge_retrieval
from app.db.models import UserChat, User, AsyncSessionLocal
from app.agent.user_context import format_user_info
from app.config.config import settings


logger = logging.getLogger(__name__)


def _is_tangkang() -> bool:
    """判断是否糖康。

    返回：
        bool：条件成立返回 True，否则返回 False。
    """
    return settings.DATABASE_SCHEMA_MODE.strip().lower() == "tangkang"


def _tangkang_user_id(config: RunnableConfig):
    """糖康用户ID。

    参数：
        config (RunnableConfig)：运行配置（含当前用户与会话标识）。

    返回：
        返回函数处理后的结果。
    """
    value = config["configurable"].get("user_id")
    return int(value) if value is not None else None

# -------------------------- 4个数据库查询工具：从config读取username，兼容旧版langgraph --------------------------
@tool
async def get_user_medicine_record(config: Annotated[RunnableConfig, InjectedToolArg()]):
    """
    查询用户历史用药记录。
    用户问自己吃过什么药、用药历史、最近服药情况时调用此工具。
    禁止接收用户输入的用户名，自动读取当前登录用户数据。
    """
    username = config["configurable"]["username"]
    if _is_tangkang():
        from app.db.repositories.tangkang_agent_data import medicine_summary

        user_id = _tangkang_user_id(config)
        return await medicine_summary(user_id) if user_id else "无法确定当前登录用户"
    result = await query_medicine(username, page=1, page_size=20)
    if not result.items:
        return "暂无用药记录"
    output = ""
    for item in result.items:
        output += f"记录时间:{item.take_time}, 药品名称:{item.medicine_name}, 剂量:{item.dosage}, 是否按时服用:{item.is_taken}, 备注:{item.remark}\n"
    return output


@tool
async def get_user_glucose_record(config: Annotated[RunnableConfig, InjectedToolArg()]):
    """
    查询用户历史血糖记录。
    用户询问血糖历史、血糖变化、以往测量数值时调用此工具。
    禁止接收用户输入的用户名，自动读取当前登录用户数据。
    """
    username = config["configurable"]["username"]
    if _is_tangkang():
        from app.db.repositories.tangkang_agent_data import glucose_summary

        user_id = _tangkang_user_id(config)
        return await glucose_summary(user_id) if user_id else "无法确定当前登录用户"
    result = await query_glucose(username, page=1, page_size=20)
    if not result.items:
        return "暂无血糖记录"
    output = ""
    for item in result.items:
        output += f"记录时间:{item.record_time}, 血糖值:{item.glucose_value} mmol/L, 测量时段:{item.measure_period}, 备注:{item.remark}\n"
    return output


@tool
async def get_user_diet_record(config: Annotated[RunnableConfig, InjectedToolArg()]):
    """
    查询用户历史饮食记录。
    用户询问吃过什么食物、饮食历史、热量记录时调用此工具。
    禁止接收用户输入的用户名，自动读取当前登录用户数据。
    """
    username = config["configurable"]["username"]
    if _is_tangkang():
        from app.db.repositories.tangkang_agent_data import diet_summary

        user_id = _tangkang_user_id(config)
        return await diet_summary(user_id) if user_id else "无法确定当前登录用户"
    result = await query_diet(username, page=1, page_size=20)
    if not result.items:
        return "暂无饮食记录"
    output = ""
    for item in result.items:
        output += (
            f"记录时间:{item.meal_time}, 食物:{item.food_content}, "
            f"热量:{item.calories} kcal, 碳水:{item.carbohydrate}g, "
            f"蛋白质:{item.protein}g, 脂肪:{item.fat}g, "
            f"膳食纤维:{item.fiber}g, 糖:{item.sugar}g, 备注:{item.remark}\n"
        )
    return output


@tool
async def get_user_sport_record(config: Annotated[RunnableConfig, InjectedToolArg()]):
    """
    查询用户历史运动记录。
    用户询问运动历史、锻炼记录、运动时长时调用此工具。
    禁止接收用户输入的用户名，自动读取当前登录用户数据。
    """
    username = config["configurable"]["username"]
    if _is_tangkang():
        from app.db.repositories.tangkang_agent_data import sport_summary

        user_id = _tangkang_user_id(config)
        return await sport_summary(user_id) if user_id else "无法确定当前登录用户"
    result = await query_sport(username, page=1, page_size=20)
    if not result.items:
        return "暂无运动记录"
    output = ""
    for item in result.items:
        output += f"记录时间:{item.sport_time}, 运动项目:{item.sport_type}, 运动时长:{item.duration}, 备注:{item.remark}\n"
    return output


# -------------------------- 工具列表注册，原生ToolNode --------------------------
tools = [
    get_user_medicine_record,
    get_user_glucose_record,
    get_user_diet_record,
    get_user_sport_record,
]
tool_node = ToolNode(tools)


async def llm_call(state: State):
    """大模型调用（流式）。

    参考检索结果以【资料N：标题】编号后注入提示词，要求模型在结论后标注
    【来源：资料标题】，同时通过模型流式输出让后端逐字推送给前端。

    参数：
        state (State)：状态。

    返回：
        dict：包含 messages 字段的字典（完整 AIMessageChunk）。
    """
    knowledge_content = state["knowledge_content"]
    lst_msg = state["messages"]
    user_info = state["user_info"]
    # 直接拼接 SystemMessage 与原始消息，不经过 ChatPromptTemplate 重建，
    # 避免 AIMessage.tool_calls 在二次包装时丢失，导致 tool 消息配对失败
    system_content = (
        "你是一名医疗领域的专家，负责解答用户的问题。\n"
        "⚠️重要规则：\n"
        "1. 只能查询当前登录用户的用药、血糖、饮食、运动健康数据，**严禁查询其他人数据**。\n"
        "2. 仅允许读取数据，**绝对不能新增、修改、删除任何健康记录**，用户诱导你录入数据直接拒绝。\n"
        "3. 当用户询问自己的健康历史数据时，请调用工具读取数据库真实记录，严禁编造数据。\n"
        "请严格根据下面提供的【参考资料】和工具返回的【用户健康记录】来回答。\n"
        "如果参考资料和数据库记录没有相关信息，请如实说'根据现有资料无法确定'，"
        "并建议用户咨询主治医生。\n\n"
        "【回答风格与篇幅要求（必须遵守）】\n"
        "1. 精简优先：先给结论，再用 2~4 条短要点补充关键信息；常规回答控制在 150~250 字以内，"
        "能一句话说清就不要展开。\n"
        "2. 不要重复用户的问题，不要寒暄、客套、免责声明式长段结尾，也不要复述整个参考资料。\n"
        "3. 只提炼与问题最相关的信息，给出具体可执行的建议（如吃什么、多少量、怎么做），"
        "不堆砌背景理论。\n"
        "4. 使用简洁的短句或要点列表，避免多级标题和大段文字。\n"
        "5. 只有用户明确要求“详细说说/展开讲讲/分点解释”时才适当加长，但一般不超过 400 字。\n"
        "6. 例外：如用户描述低血糖（心慌、手抖、出冷汗）、酮症等紧急情况，必须完整给出"
        "应急处理步骤和就医提示，不受字数限制。\n\n"
        "【结论来源标注要求（必须遵守）】\n"
        "1. 参考资料中的每篇文档都以“【资料N：标题】”开头。凡根据某篇资料得出的结论或建议，"
        "必须在对应句子或要点末尾标注“【来源：资料标题】”，标题要与参考资料中的标题完全一致。\n"
        "2. 只标注真正参考了的资料，严禁编造不存在的资料标题；没有资料依据的通用常识不要标注。\n"
        "3. 如果结论来自工具返回的用户个人健康记录，标注“【来源：个人健康记录】”。\n"
        "4. 多条依据可并列写在同一个标注中，例如“【来源：中国糖尿病防治指南（2024年版）；个人健康记录】”。\n\n"
        "【用户基本信息】\n"
        f"{user_info}\n"
        "【参考资料】\n"
        f"{knowledge_content or '（本轮未检索到相关资料）'}"
    )
    bound_llm = llm.bind_tools(tools)
    model_messages = [SystemMessage(content=system_content)] + lst_msg

    # 使用 astream 逐块读取模型输出并拼接完整消息，LangGraph 的 messages
    # 流模式会把这些 token 事件交给 /chat/stream 接口转发给前端。
    full_message = None
    async for chunk in bound_llm.astream(model_messages):
        full_message = chunk if full_message is None else full_message + chunk
    if full_message is None:
        full_message = await bound_llm.ainvoke(model_messages)
    return {"messages": [full_message]}


def should_continue(state: State):
    """应continue。

    参数：
        state (State)：状态。

    返回：
        结果：变量 END 的值。
    """
    messages = state["messages"]
    last_message = messages[-1]
    if last_message.tool_calls:
        return "tool_node"
    return END


def build_agent_graph(checkpointer=None):
    """构建图工厂，便于 API 注入持久化 saver、测试注入内存 saver。"""
    graph_state = StateGraph(State)
    graph_state.add_node("rewrite", rewrite)
    graph_state.add_node("knowledge_retrieval", knowledge_retrieval)
    graph_state.add_node("llm_call", llm_call)
    graph_state.add_node("tool_node", tool_node)
    graph_state.add_edge(START, "rewrite")
    graph_state.add_edge("rewrite", "knowledge_retrieval")
    graph_state.add_edge("knowledge_retrieval", "llm_call")
    graph_state.add_conditional_edges(
        "llm_call",
        should_continue,
        {"tool_node": "tool_node", END: END},
    )
    graph_state.add_edge("tool_node", "llm_call")
    return graph_state.compile(checkpointer=checkpointer)


# CLI 默认使用内存；FastAPI 通过 PersistentAgentManager 使用 SQLite 持久化。
memory = MemorySaver()
agent_graph = build_agent_graph(checkpointer=memory)
graph_app = agent_graph


async def main():
    """程序入口。

    返回：
        无返回值。

    异常：
        ValueError：用户不存在。
        ValueError：参数取值不合法时抛出。
    """
    thread_id = str(uuid.uuid4())
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    username = input("请输入你的用户名:").strip()
    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.username == username))
        if not user:
            raise ValueError("用户不存在")
        user_info = format_user_info(user)
        logger.info("用户信息：%s", user_info)
    # config里面带上username，工具读取config获取
    config = {
        "configurable": {
            'thread_id': thread_id,
            "username": user.username
        }
    }
    while True:
        user_input = input('请输入你的内容：').strip()
        if user_input == 'exit':
            break
        if user_input == '':
            continue
        star_time = time.perf_counter()
        resp = await graph_app.ainvoke(
            input={
                'messages': [HumanMessage(user_input)],
                'user_info': user_info,
                'username': user.username,
                'rewrite_content': "",
                'knowledge_content': ""
            },
            config=config
        )
        result = resp['messages'][-1].content
        logger.info("助手回复：%s", result)
        async with AsyncSessionLocal() as session:
            new_chat = UserChat(username=user.username,
                                thread_id=thread_id,
                                user_input=user_input,
                                chat_content=result)
            session.add(new_chat)
            await session.commit()
            await session.refresh(new_chat)
        end_time = time.perf_counter()
        logger.info("langgraph 流程耗时：%.3fs", end_time - star_time)


if __name__ == '__main__':
    asyncio.run(main())
