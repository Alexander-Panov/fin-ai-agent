import asyncio

import streamlit as st
from langchain_core.messages import HumanMessage

from ai.ai_assistant import get_graph, prompt_ai
from config import settings
from ui.chats import (
    list_all_chats,
    delete_chat,
    get_chat_history,
    get_chat_name,
    create_new_chat,
    display_message
)
from ui.utils import remove_header


def app():
    # Конфигурация страницы
    st.set_page_config(
        page_title="Вайбтрейдер",
        page_icon="🤖",
        layout="wide",
        initial_sidebar_state="expanded"
    )

    if not settings.DEBUG:
        remove_header()

    # --- Работа с сессиями ---
    if "chats" not in st.session_state:
        st.session_state.chats = list_all_chats()
    # Initialize session state variables
    if "current_chat_id" not in st.session_state:
        st.session_state.current_chat_id = get_chat_name()
        st.session_state.chats.insert(0, st.session_state.current_chat_id)
    if "messages" not in st.session_state:
        st.session_state.messages = get_chat_history(st.session_state.current_chat_id)

    if "graph_input" not in st.session_state:
        st.session_state.graph_input = None

    # Боковая панель
    with st.sidebar:
        # Выбор сессии
        st.markdown("### 💬 Сессии")
        chosen_chat_id = st.selectbox(
            "Выберите сессию",
            st.session_state.chats,
            index=st.session_state.chats.index(
                st.session_state.current_chat_id) if st.session_state.current_chat_id in st.session_state.chats else 0,
            key="session_select",
        )

        if chosen_chat_id and chosen_chat_id != st.session_state.current_chat_id:
            st.session_state.current_chat_id = chosen_chat_id
            st.session_state.messages = get_chat_history(chosen_chat_id)
            st.rerun()

        # Кнопки управления сессиями
        with st.container(horizontal=True, gap=None):
            if st.button("Новая", icon="➕"):
                create_new_chat()

            if st.button("Удалить", icon="❌") and st.session_state.current_chat_id:
                delete_chat_id = st.session_state.current_chat_id
                delete_chat(delete_chat_id)
                st.session_state.chats.remove(delete_chat_id)
                if len(st.session_state.chats) == 0:
                    create_new_chat()
                else:
                    st.session_state.current_chat_id = st.session_state.chats[0]
                    st.session_state.messages = get_chat_history(st.session_state.current_chat_id)
                st.toast(f"Сессия {delete_chat_id} удалена", icon="✅")
                st.rerun()

        # Кнопка очистки истории
        if st.button("🗑️ Очистить историю", use_container_width=True):
            delete_chat(st.session_state.current_chat_id)
            st.session_state.messages = []
            st.rerun()

        st.divider()

        st.subheader("Аккаунт Finam", anchor=False)
        # Finam API секция
        with st.expander("🔑 Finam API", expanded=False):
            st.text_input("finam_api_key", st.session_state.get("finam_api_key", settings.FINAM_API_KEY),
                          key="finam_api_key", label_visibility="collapsed", type="password")

        st.text_input("ID счёта", st.session_state.get("finam_account_id", settings.FINAM_ACCOUNT_ID),
                      key="finam_account_id")

        # Статус API токена
        # if st.session_state.finam_account_id

        st.divider()

        # Выбор модели и провайдера (единый список)
        with st.expander("⚙️ AI настройки"):
            model_labels, model_values = zip(*settings.MODEL_OPTIONS)
            selected_label = st.selectbox("Выбранная модель", model_labels, key="model_select")
            selected_model = model_values[model_labels.index(selected_label)]

            st.session_state.selected_model = selected_model

            st.text_input("Openrouter API Key", type="password",
                          value=st.session_state.get("openai_key", settings.OPENROUTER_API_KEY), key="api_key")

            # Температура
            st.slider("Температура", min_value=0.0, max_value=1.0, key="temperature",
                      value=st.session_state.get("temperature", 0.1), step=0.1)

    graph = get_graph()

    # Основная область
    st.title("🤖 Вайбтрейдер", anchor=False)
    st.caption("Интеллектуальный помощник для работы с Finam TradeAPI")

    if not st.session_state.messages:
        # Примеры вопросов
        st.subheader("💡 Примеры вопросов:", anchor=False)

        example_questions = [
            "Какая цена Сбербанка?",
            "Покажи мой портфель",
            "Что в стакане по Газпрому?",
            "Покажи свечи YDEX за последние дни",
            "Какие у меня активные ордера?",
            "Детали моей сессии"
        ]

        with st.container(horizontal=True):
            for question in example_questions:
                if st.button(question, key=f"ex_{question}"):
                    user_msg = HumanMessage(content=question)
                    st.session_state.messages.append(user_msg)
                    st.session_state.graph_input = {"messages": question}
                    st.rerun()
    else:
        for msg in st.session_state.messages:
            display_message(msg)

    # Поле ввода
    if prompt := st.chat_input("Задайте вопрос..."):
        # ---- Пользовательское сообщение ----
        user_msg = HumanMessage(content=prompt)
        st.session_state.messages.append(user_msg)
        display_message(user_msg)
        st.session_state.graph_input = {"messages": user_msg}

    # ---- Генерация ответа ассистента ----
    if graph_input := st.session_state.graph_input:
        config = {"configurable": {"thread_id": st.session_state.current_chat_id}}
        asyncio.run(prompt_ai(graph, graph_input, config))
        st.session_state.graph_input = None


if __name__ == '__main__':
    app()
