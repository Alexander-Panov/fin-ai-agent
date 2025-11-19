import sqlite3

import streamlit as st
from langchain_core.messages import BaseMessage
from langgraph.checkpoint.base import Checkpoint
from langgraph.checkpoint.sqlite import SqliteSaver

from ai.tools.utils import deserialize_output
from src.config import settings
from src.logger import logger


def list_all_chats():
    """Возвращает список всех thread_id (сессий) в БД SqliteSaver."""
    try:
        conn = sqlite3.connect(settings.MEMORY_PATH)
        cursor = conn.execute("""
                              SELECT DISTINCT thread_id
                              FROM checkpoints
                              WHERE thread_id IS NOT NULL
                              ORDER BY thread_id DESC;
                              """)

        rows = cursor.fetchall()
        conn.close()
        # Численная сортировка
        thread_ids = [row[0] for row in rows]
        return sorted(thread_ids,
                      key=lambda x: int(x.split('_')[1]) if x.startswith('chat_') and x.split('_')[1].isdigit() else 0,
                      reverse=True)
    except Exception as e:
        logger.error(f"Error listing sessions: {e}")
        return []


def delete_chat(chat_id: str):
    """Удаляет все данные по указанной сессии (thread_id) из БД."""
    conn = sqlite3.connect(settings.MEMORY_PATH)
    try:
        conn.execute("DELETE FROM checkpoints WHERE thread_id = ?", (chat_id,))
        conn.execute("DELETE FROM writes WHERE thread_id = ?", (chat_id,))
        conn.commit()
    except Exception as e:
        logger.error(f"Error deleting chat {chat_id}: {e}")
    finally:
        conn.close()


def get_chat_history(chat_id: str):
    """Возвращает channel_values сохранённого чекпойнта для указанного thread_id.
    Если нет данных — возвращает пустой список (согласно интерфейсу main.py ожидание списка сообщений)."""
    try:
        with SqliteSaver.from_conn_string(str(settings.MEMORY_PATH)) as ckp:
            result: Checkpoint | None = ckp.get({"configurable": {"thread_id": chat_id}})

        if result is None:
            return []
        # channel_values может содержать ключ messages
        channel_values = result.get("channel_values", {})
        return channel_values.get("messages", [])
    except Exception as e:
        logger.error(f"Error getting chat history for {chat_id}: {e}")
        return []


def get_chat_name():
    counter = len(st.session_state.chats) + 1
    while (new_chat_id := f"chat_{counter}") in st.session_state.chats:
        counter += 1
    return new_chat_id


def create_new_chat():
    """Create a new chat and switch to it"""
    new_chat_id = get_chat_name()
    st.session_state.current_chat_id = new_chat_id
    st.session_state.messages = get_chat_history(new_chat_id)
    st.session_state.chats.insert(0, new_chat_id)
    st.rerun()


# --- Вспомогательная функция для отображения сообщений ---
def display_message(message: BaseMessage):
    """Отобразить сообщение в Streamlit-чате."""
    if content := message.content:
        type = message.type
        role = "human" if type == "human" else "assistant"
        with st.chat_message(role):
            # Если это tool message
            if type == "tool":
                tool_name = message.name
                with st.expander(f"Вызов инструмента \"{tool_name}\"", expanded=False,
                                 icon=content[0] if content[0] in ["❌", "✅"] else None):
                    if message.status == "success":
                        if tool_name == "run_python_code":
                            st.code(content)
                        else:
                            st.text_area("Результат", content, key=f"result_{message.id}")
                    else:
                        st.error(content)
                if artifacts := message.artifact:
                    for output_type, output in artifacts:
                        if output_type != "none":
                            st.write(deserialize_output(output_type, output))
                return
            st.write(content)
