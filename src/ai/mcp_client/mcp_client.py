import asyncio

from fastmcp import Client
from mcp import Tool

from config import settings

mcp_config = {
    "mcpServers": {
        "finam": {
            "transport": "http",
            "url": f"{settings.MCP_SERVER_URL}/mcp"
        },
    }
}


class MCPBinding:
    """Binding для доступа к MCP серверу из sandbox"""

    def __init__(self, finam_api_key: str, finam_account_id: str):
        config = mcp_config.copy()
        if finam_api_key and finam_account_id:
            # noinspection PyTypeChecker
            config["mcpServers"]["finam"]["headers"] = {"FINAM-API-KEY": finam_api_key,
                                                        "FINAM-ACCOUNT-ID": finam_account_id}
        self._client = Client(config)

    def call_tool(self, name: str, **kwargs):
        """Вызов MCP tool (для llm)"""
        return asyncio.run(self.async_call_tool(name, **kwargs))

    async def async_call_tool(self, name: str, **kwargs) -> dict:
        """Вызов MCP tool"""
        async with self._client:
            return (await self._client.call_tool(name, kwargs)).structured_content


async def get_tool_list() -> list[Tool]:
    """Получение списка доступных tools"""
    async with Client(mcp_config) as client:
        return await client.list_tools()
