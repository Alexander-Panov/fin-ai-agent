import streamlit as st
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import StateGraph

from ai.graph import build_agent_graph
from config import settings
from ui.chats import display_message


def get_graph():
    params = {
        "model": st.session_state.selected_model,
        "api_key": st.session_state.api_key,
        "temperature": st.session_state.temperature,
        "finam_api_key": st.session_state.finam_api_key,
        "finam_account_id": st.session_state.finam_account_id,
    }
    if (
            "graph" not in st.session_state or
            "graph_params" not in st.session_state or
            st.session_state.graph_params != params
    ):
        st.session_state.graph = build_agent_graph(**params)
        st.session_state.graph_params = params
    return st.session_state.graph


async def prompt_ai(graph: StateGraph, graph_input, config):
    async with AsyncSqliteSaver.from_conn_string(settings.MEMORY_PATH) as memory:
        # Создаем checkpointer
        graph = graph.compile(checkpointer=memory)

        with st.spinner(f"Отвечает модель {st.session_state.selected_model}..."):
            async for event in graph.astream(graph_input, config=config | {"recursion_limit": 30}, stream_mode="updates"):
                # Получаем сообщения от первого найденного узла графа
                messages = next(
                    (event[node].get("messages", [])
                     for node in ["model", "tools"]
                     if node in event),
                    []
                )

                for message in messages:
                    display_message(message)
                    st.session_state.messages.append(message)
