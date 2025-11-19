from datetime import datetime

from langchain_core.messages import AIMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_openai import ChatOpenAI
from langgraph.constants import START
from langgraph.graph import StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from ai.mcp_client import generate_mcp_files
from ai.mcp_client.utils import get_mcp_file_tree
from ai.prompt import system_prompt
from ai.state import AgentState
from ai.tools import create_code_executor_tool, mcp_tools
from logger import logger


def build_agent_graph(model, api_key, finam_api_key, finam_account_id, temperature=0.1, **kwargs):
    # Синхронизировать инструменты
    generate_mcp_files()

    # Создаём MCP binding с credentials
    code_tool = create_code_executor_tool(finam_api_key, finam_account_id)

    tools = mcp_tools + [code_tool]

    # LLM с tools
    llm = ChatOpenAI(base_url="https://openrouter.ai/api/v1", model=model, api_key=api_key,
                     temperature=temperature).bind_tools(tools)

    prompt = ChatPromptTemplate.from_messages([
        SystemMessage(
            system_prompt.format(file_tree=get_mcp_file_tree(), datetime=datetime.now().strftime('%d.%m.%Y %H:%M'))),
        MessagesPlaceholder(variable_name="messages"),
    ])
    assistant = prompt | llm.with_retry()

    async def call_model(state: AgentState):
        additional_kwargs = {"model": model}
        try:
            response = await assistant.ainvoke(state)
            # Добавляем информацию о модели в metadata сообщения
            response.additional_kwargs |= additional_kwargs
            return {"messages": [response]}
        except Exception as e:
            logger.error(f"Error in call_model: {e}")
            error_msg = AIMessage(content=f"Произошла ошибка при обработке запроса: {str(e)}",
                                  additional_kwargs=additional_kwargs)
            return {"messages": [error_msg]}

    # Построение графа
    builder = StateGraph(AgentState)
    builder.add_node("model", call_model)
    builder.add_node("tools", ToolNode(tools))

    # Маршрутизация
    builder.add_edge(START, "model")
    builder.add_conditional_edges("model", tools_condition)
    builder.add_edge("tools", "model")

    return builder
