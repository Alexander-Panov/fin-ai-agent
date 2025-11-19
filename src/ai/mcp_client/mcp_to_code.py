import hashlib
import json
import re
from typing import Any

from datamodel_code_generator.parser.jsonschema import JsonSchemaParser
from mcp import Tool

from ai.mcp_client.mcp_client import mcp_config
from config import settings

_INPUT_MODEL_NAME = "Input"


def mcp_to_code(tools: list[Tool]):
    """
    - Проход циклом по инструментам
    - Проверка кэша на tool объект
    - Если инструмента уже существует и не был изменен - continue
    - Иначе получение очищенного имени инструмента через get_mcp_name_and_file_dir
    - Конвертирование в Python код через create_mcp_python_code
    - Запись в файла в settings.MCP_SERVERS_DIR в папке
    :param tools:
    :return:
    """
    cache = _load_cache()
    updated = False

    for tool in tools:
        tool_hash = _tool_hash(tool)

        # Проверяем, изменился ли инструмент
        if cache.get(tool.name) == tool_hash:
            continue

        # Генерируем код
        cleared_name, file_path = get_mcp_name_and_file_dir(tool)
        python_code = create_mcp_python_code(cleared_name, tool)

        # Сохраняем файл
        full_path = settings.MCP_SERVERS_DIR / file_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(python_code, encoding="utf-8")

        # Создаем __init__.py в родительских директориях
        _ensure_init_files(file_path)

        # Обновляем кэш
        cache[tool.name] = tool_hash
        updated = True

    if updated:
        _save_cache(cache)


def create_mcp_python_code(cleared_tool_name: str, tool: Tool) -> str:
    """
    Создает tool python code по имени инструмента (cleared_tool_name) с docstring (tool.description)
    входной (tool.inputSchema) и выходной (tool.outputSchema) схемой, преобразованные в pydantic модели.
    """
    _OUTPUT_MODEL_NAME = ''.join(word.capitalize() for word in tool.name.split('_')) + "Output"
    # Генерируем модели для inputSchema и outputSchema
    input_models = _generate_pydantic_models(tool.inputSchema, _INPUT_MODEL_NAME)
    output_models = _generate_pydantic_models(tool.outputSchema, _OUTPUT_MODEL_NAME)

    input_models, input_model_code = _extract_input_model_code(input_models)

    # Извлекаем параметры функции
    params_str, args_str = _extract_function_params(input_model_code)

    # Возвращаемый тип
    return_type = _OUTPUT_MODEL_NAME if output_models else "None"

    # Формируем вызов MCP tool
    mcp_call = f'mcp.call_tool("{tool.name}"' + (f", {args_str}" if args_str else "") + ")"

    # Оборачиваем в model_validate если есть Output модель
    return_statement = f"{return_type}.model_validate({mcp_call})" if output_models else mcp_call

    # Собираем код
    code_parts = []

    # Module docstring
    if tool.description:
        code_parts.append(f'"""{tool.description}"""')
        code_parts.append("")

    # Импорты и модели
    if input_models or output_models:
        # Объединяем модели и убираем повторяющиеся импорты/блоки
        combined = _merge_models(input_models, output_models)
        code_parts.append(combined)
    else:
        code_parts.append("from typing import Any")

    # Функция
    code_parts.extend([
        "",
        "",
        f"def {cleared_tool_name}({params_str}) -> {return_type}:",
        f"    return {return_statement}"
    ])

    return "\n".join(code_parts)


def get_mcp_name_and_file_dir(tool: Tool) -> tuple[str, str]:
    """Получает имя инструмента, смотрит на вхождение в config['mcpServers'] возвращает очищенное имя и путь для сохранения
    Пример: finam_assets_get_params -> get_params, finam/assets/get_params.py
    market_data_get_last_quote -> get_last_quote, finam/market_data/get_last_quote.py (в этом случае всего 1 mcp_server - finam)"""
    server_names = list(mcp_config["mcpServers"].keys())

    # Ищем префикс сервера в имени инструмента
    server_prefix = next((name for name in server_names if tool.name.startswith(f"{name}_")),
                         server_names[0] if server_names else "default")

    # Убираем префикс сервера из имени
    name_without_server = tool.name.removeprefix(f"{server_prefix}_") if tool.name.startswith(
        f"{server_prefix}_") else tool.name

    # Получаем категорию из метаданных
    category = None
    if tool.meta and (tags := tool.meta.get('_fastmcp', {}).get('tags')):
        category = tags[0]

    # Если есть категория, убираем её из имени и создаём путь с категорией
    if category:
        # Убираем категорию из начала имени (например, market_data_get_bars -> get_bars)
        cleared_name = name_without_server.removeprefix(f"{category}_")
        file_path = f"{server_prefix}/{category}/{cleared_name}.py"
    else:
        # Если нет категории, просто сохраняем в корень сервера
        cleared_name = name_without_server
        file_path = f"{server_prefix}/{name_without_server}.py"

    return cleared_name, file_path


def _tool_hash(tool: Tool) -> str:
    """Вычисляет хэш инструмента для проверки изменений"""
    tool_data = {
        "name": tool.name,
        "description": tool.description,
        "inputSchema": tool.inputSchema,
        "outputSchema": tool.outputSchema,
        "meta": tool.meta,
    }
    return hashlib.md5(json.dumps(tool_data, sort_keys=True).encode()).hexdigest()


def _load_cache() -> dict[str, str]:
    """Загружает кэш хэшей инструментов"""
    cache_file = settings.MCP_SERVERS_DIR / ".tool_cache.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text())
    return {}


def _save_cache(cache: dict[str, str]):
    """Сохраняет кэш хэшей инструментов"""
    cache_file = settings.MCP_SERVERS_DIR / ".tool_cache.json"
    settings.MCP_SERVERS_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(cache, indent=2))


def _ensure_init_files(file_path: str):
    """
    Creates __init__.py files in all parent directories to make them Python packages.

    Example: for 'finam/account/get_info.py' creates:
    - finam/__init__.py
    - finam/account/__init__.py
    """
    from pathlib import Path

    # Get all parent directories except the root settings.MCP_SERVERS_DIR
    parts = Path(file_path).parts[:-1]  # Exclude the .py file itself

    for i in range(len(parts)):
        # Build path to each parent directory
        dir_path = settings.MCP_SERVERS_DIR / Path(*parts[:i + 1])
        init_file = dir_path / "__init__.py"

        # Create __init__.py if it doesn't exist
        if not init_file.exists():
            init_file.write_text("", encoding="utf-8")


def _merge_imports(imports: list[str]) -> list[str]:
    """Мержит импорты из одного модуля в один импорт"""
    from_imports = {}
    simple_imports = []

    for imp in filter(None, map(str.strip, imports)):
        if match := re.match(r'from\s+(\S+)\s+import\s+(.+)', imp):
            module, items = match.groups()
            from_imports.setdefault(module, set()).update(i.strip() for i in items.split(','))
        elif imp not in simple_imports:
            simple_imports.append(imp)

    return [f'from {m} import {", ".join(sorted(items))}' for m, items in from_imports.items()] + simple_imports


def _merge_models(input_models: str, output_models: str) -> str:
    """Объединяет input и output модели, удаляя дублирующиеся импорты и блоки"""
    input_imports, input_blocks = _extract_imports_and_blocks(input_models)
    output_imports, output_blocks = _extract_imports_and_blocks(output_models)

    unique_imports = _merge_imports(input_imports + output_imports)

    seen_names = set()
    unique_blocks = []

    for block in filter(None, input_blocks + output_blocks):
        if match := re.match(r'class\s+(\w+)', block):
            name = match.group(1)
            if name in seen_names:
                continue
            seen_names.add(name)
        unique_blocks.append(block)

    return "\n".join(unique_imports) + "\n\n\n" + "\n\n\n".join(unique_blocks)


def _extract_imports_and_blocks(code: str) -> tuple[list[str], list[str]]:
    """Извлекает импорты и блоки кода из строки"""
    if not code:
        return [], []

    parts = [p for p in code.split("\n\n\n") if p.strip()]
    imports = [line for p in parts if p.lstrip().startswith(("from ", "import ")) for line in p.split("\n")]
    blocks = [p for p in parts if not p.lstrip().startswith(("from ", "import "))]

    return imports, blocks


def _extract_input_model_code(code: str):
    # Делим на блоки и фильтруем Input класс
    input_model_code = ""
    parts = code.split("\n\n\n")
    filtered_parts = []
    for part in parts:
        # Пропускаем блок, который определяет Root класс
        if f"class {_INPUT_MODEL_NAME}(BaseModel):" not in part:
            filtered_parts.append(part)
        else:
            input_model_code = part

    return "\n\n\n".join(filtered_parts), input_model_code


def _generate_pydantic_models(schema: dict[str, Any], class_name: str = "Model") -> str:
    """Генерирует Pydantic модели из JSON Schema используя datamodel-code-generator"""
    if not schema:
        return ""

    # Подготавливаем схему для генератора
    schema_with_title = {**schema, "title": class_name}
    schema_json = json.dumps(schema_with_title, indent=2)

    parser = JsonSchemaParser(
        schema_json,
        use_standard_collections=True,
        use_union_operator=True,
    )

    generated_code = parser.parse()
    return generated_code.strip()


def _extract_function_params(code: str) -> tuple[str, str]:
    """Извлекает параметры функции и аргументы для call_mcp_tool из Pydantic Input модели"""
    if not code:
        return "", ""
    # Заменяем переносы внутри Field на пробелы
    code = re.sub(r'Field\s*\(((?:[^()]|\([^()]*\))*)\)', lambda m: f'Field({re.sub(r"\s+", " ", m.group(1))})', code,
                  flags=re.DOTALL)

    required, optional, args = [], [], []

    for line in code.split('\n'):
        line = line.strip().rstrip(',')
        if not line or line.startswith(('class ', '"""', '#')) or ':' not in line:
            continue

        name, type_and_default = (p.strip() for p in line.split(':', 1))
        args.append(f"{name}={name}")

        if '=' in type_and_default:
            type_part, default_part = (p.strip() for p in type_and_default.split('=', 1))
            optional.append(f"{name}: {type_part} = {default_part}")
        else:
            required.append(f"{name}: {type_and_default}")

    return ", ".join(required + optional), ", ".join(args)
