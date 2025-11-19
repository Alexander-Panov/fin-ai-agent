from langchain.tools import tool

from ai.mcp_client import get_short_tool_description
from config import settings


@tool
def list_tool(path: str = "/") -> str:
    """List of short descriptions of all tools in the specified directory"""
    target_dir = settings.MCP_SERVERS_DIR / path.lstrip("/")

    if not target_dir.exists() or not target_dir.is_dir():
        return f"Directory {path} not found"

    descriptions = []
    for py_file in sorted(target_dir.rglob("*.py")):
        if "__pycache__" in str(py_file) or py_file.name == "__init__.py":
            continue
        desc = get_short_tool_description(py_file)
        if desc:
            descriptions.append(desc)

    return "\n\n".join(descriptions) if descriptions else "No tools found"


@tool
def read_tool(tool_name: str | list[str]) -> str:
    """Get detailed description of one or more tools to understand their interface"""
    tool_names = [tool_name] if isinstance(tool_name, str) else tool_name
    results = []

    for name in tool_names:
        # Remove .py extension if present
        clean_name = name.removesuffix(".py")

        # Support both "." and "/" as separators
        normalized_name = clean_name.replace("/", ".")
        parts = normalized_name.split(".")
        file_path = settings.MCP_SERVERS_DIR / "/".join(parts[:-1]) / f"{parts[-1]}.py"

        if not file_path.exists():
            results.append(f"Tool {name} not found")
            continue

        try:
            content = file_path.read_text(encoding="utf-8")
            results.append(f"=== {name} ===\n{content}")
        except Exception as e:
            results.append(f"Error reading {name}: {e}")

    return "\n\n".join(results)


mcp_tools = [list_tool, read_tool]
