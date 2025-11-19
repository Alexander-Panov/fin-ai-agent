import asyncio
import importlib.util
import sys
from pathlib import Path

from ai.mcp_client import get_tool_list, mcp_to_code
from config import settings

# Source - https://stackoverflow.com/a/59109706
# Posted by Aaron Hall, modified by community. See post 'Timeline' for change history
# Retrieved 2025-11-20, License - CC BY-SA 4.0

# prefix components:
space =  '    '
branch = '│   '
# pointers:
tee =    '├── '
last =   '└── '


def tree(dir_path: Path, prefix: str=''):
    """A recursive generator, given a directory Path object
    will yield a visual tree structure line by line
    with each line prefixed by the same characters

    Only includes directories and .py files
    """
    contents = list(dir_path.iterdir())
    # Filter: only directories and .py files
    contents = [p for p in contents if p.is_dir() or (p.is_file() and p.suffix == '.py' and p.name != '__init__.py')]
    # contents each get pointers that are ├── with a final └── :
    pointers = [tee] * (len(contents) - 1) + [last]
    for pointer, path in zip(pointers, contents):
        yield prefix + pointer + path.name
        if path.is_dir(): # extend the prefix and recurse:
            extension = branch if pointer == tee else space
            # i.e. space because last, └── , above so no more |
            yield from tree(path, prefix=prefix+extension)


def get_mcp_file_tree():
    """Возвращает строку содержимого MCP серверов. Пример
servers
├── google-drive
│   ├── getDocument.py
│   ├── ... (other tools)
│   └── index.py
├── salesforce
│   ├── updateRecord.py
│   ├── ... (other tools)
│   └── index.py
└── ... (other servers)
"""
    return '\n'.join(tree(settings.MCP_SERVERS_DIR))


def get_short_tool_description(path: Path):
    """Дает краткое описание для инструмента. Пример:
    finam.assets.get_info
    Description: Получение информации по счету"""
    if not path.exists() or not path.is_file() or path.suffix != '.py':
        return None

    try:
        relative_path = path.relative_to(settings.MCP_SERVERS_DIR)
        tool_name = '.'.join(relative_path.parts[:-1]) + '.' + path.stem

        spec = importlib.util.spec_from_file_location(f"mcp_tool_{path.stem}", path)
        if not spec or not spec.loader:
            return None

        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)

        description = module.__doc__ or "No description available"
        del sys.modules[spec.name]

        return f"{tool_name}\nDescription: {description}"
    except Exception:
        return None


def generate_mcp_files():
    """Сгенерировать API обертку"""
    tools = asyncio.run(get_tool_list())
    mcp_to_code(tools)
