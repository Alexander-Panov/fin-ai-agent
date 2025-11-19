# -*- coding: utf-8 -*-
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest
from mcp import Tool

from ai.mcp_client import get_short_tool_description
from ai.mcp_client.mcp_to_code import (
    get_mcp_name_and_file_dir,
    create_mcp_python_code,
    mcp_to_code,
    _tool_hash,
    _merge_models,
    _merge_imports,
)
from ai.mcp_client.utils import tree, get_mcp_file_tree


@pytest.fixture
def sample_tool():
    """Создает пример инструмента для тестирования"""
    # noinspection PyTypeChecker
    tool = Tool(
        name='account_get_info',
        description='Получение информации по конкретному счету',
        inputSchema={'properties': {}, 'type': 'object'},
        outputSchema={
            '$defs': {
                'FinamDecimal': {
                    'description': 'A custom decimal type for Finam API responses.',
                    'properties': {
                        'value': {'default': '0.0', 'type': 'string'}
                    },
                    'type': 'object'
                },
                'Position': {
                    'properties': {
                        'symbol': {'type': 'string'},
                        'quantity': {'$ref': '#/$defs/FinamDecimal'},
                        'average_price': {'$ref': '#/$defs/FinamDecimal'},
                    },
                    'required': ['symbol', 'quantity', 'average_price'],
                    'type': 'object'
                }
            },
            'properties': {
                'account_id': {'type': 'string'},
                'type': {'type': 'string'},
                'equity': {'$ref': '#/$defs/FinamDecimal'},
                'positions': {'items': {'$ref': '#/$defs/Position'}, 'type': 'array'},
            },
            'required': ['account_id', 'type', 'equity'],
            'type': 'object'
        },
        _meta={'_fastmcp': {'tags': ['account']}}
    )
    return tool


@pytest.fixture
def tool_with_params():
    """Создает инструмент с параметрами"""
    # noinspection PyTypeChecker
    tool = Tool(
        name='market_data_get_bars',
        description='Получение свечей',
        inputSchema={
            'properties': {
                'symbol': {'type': 'string'},
                'timeframe': {'type': 'string'},
                'count': {'type': 'integer'}
            },
            'required': ['symbol', 'timeframe'],
            'type': 'object'
        },
        outputSchema={
            'properties': {
                'bars': {'type': 'array', 'items': {'type': 'object'}}
            },
            'type': 'object'
        },
        _meta={'_fastmcp': {'tags': ['market_data']}}
    )
    return tool


@pytest.fixture
def mock_config():
    """Мокирует конфигурацию MCP серверов"""
    return {
        "mcpServers": {
            "finam": {
                "transport": "http",
                "url": "http://localhost:3000/mcp"
            }
        }
    }


@pytest.fixture
def temp_mcp_dir():
    """Создает временную директорию для MCP файлов"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@contextmanager
def mcp_patched_environment(config, mcp_dir):
    """Контекстный менеджер для патчинга конфигурации и директорий MCP"""
    with patch('ai.mcp_client.mcp_to_code.mcp_config', config), \
            patch('ai.mcp_client.mcp_to_code.MCP_SERVERS_DIR', mcp_dir):
        yield


@contextmanager
def utils_patched_environment(mcp_dir):
    """Контекстный менеджер для патчинга директории MCP в utils"""
    with patch('ai.mcp_client.utils.MCP_SERVERS_DIR', mcp_dir):
        yield


@pytest.fixture
def tool_factory():
    """Фабрика для создания Tool объектов с разными параметрами"""

    def _create_tool(name='test_tool', description='Test',
                     input_schema=None, output_schema=None, meta=None):
        # noinspection PyTypeChecker
        tool = Tool(
            name=name,
            description=description,
            inputSchema=input_schema or {'properties': {}, 'type': 'object'},
            outputSchema=output_schema,
        )
        tool.meta = meta
        return tool

    return _create_tool


class TestGetMcpNameAndFileDir:
    def test_with_server_prefix(self, mock_config, tool_factory):
        """Тест с префиксом сервера в имени"""
        with mcp_patched_environment(mock_config, None):
            tool = tool_factory(name='finam_account_get_info', meta={'_fastmcp': {'tags': ['account']}})
            cleared_name, file_path = get_mcp_name_and_file_dir(tool)

            assert cleared_name == 'get_info'
            assert file_path == 'finam/account/get_info.py'

    def test_without_server_prefix(self, mock_config, tool_factory):
        """Тест без префикса сервера"""
        with mcp_patched_environment(mock_config, None):
            tool = tool_factory(name='market_data_get_bars', meta={'_fastmcp': {'tags': ['market_data']}})
            cleared_name, file_path = get_mcp_name_and_file_dir(tool)

            assert cleared_name == 'get_bars'
            assert file_path == 'finam/market_data/get_bars.py'

    def test_simple_name(self, mock_config, tool_factory):
        """Тест простого имени без подчеркивания"""
        with mcp_patched_environment(mock_config, None):
            tool = tool_factory(name='test')
            cleared_name, file_path = get_mcp_name_and_file_dir(tool)

            assert cleared_name == 'test'
            assert file_path == 'finam/test.py'

    def test_multiple_servers(self, tool_factory):
        """Тест с несколькими MCP серверами"""
        multi_server_config = {
            "mcpServers": {
                "finam": {"transport": "http", "url": "http://localhost:3000/mcp"},
                "binance": {"transport": "http", "url": "http://localhost:3001/mcp"},
                "tinkoff": {"transport": "http", "url": "http://localhost:3002/mcp"}
            }
        }

        with mcp_patched_environment(multi_server_config, None):
            # Тест с префиксом finam
            tool1 = tool_factory(name='finam_account_get_info', meta={'_fastmcp': {'tags': ['account']}})
            cleared_name1, file_path1 = get_mcp_name_and_file_dir(tool1)
            assert cleared_name1 == 'get_info'
            assert file_path1 == 'finam/account/get_info.py'

            # Тест с префиксом binance
            tool2 = tool_factory(name='binance_market_data_get_ticker', meta={'_fastmcp': {'tags': ['market_data']}})
            cleared_name2, file_path2 = get_mcp_name_and_file_dir(tool2)
            assert cleared_name2 == 'get_ticker'
            assert file_path2 == 'binance/market_data/get_ticker.py'

            # Тест с префиксом tinkoff
            tool3 = tool_factory(name='tinkoff_orders_create', meta={'_fastmcp': {'tags': ['orders']}})
            cleared_name3, file_path3 = get_mcp_name_and_file_dir(tool3)
            assert cleared_name3 == 'create'
            assert file_path3 == 'tinkoff/orders/create.py'

            # Тест БЕЗ префикса (должен использовать первый сервер)
            tool4 = tool_factory(name='portfolio_get_stats', meta={'_fastmcp': {'tags': ['portfolio']}})
            cleared_name4, file_path4 = get_mcp_name_and_file_dir(tool4)
            assert cleared_name4 == 'get_stats'
            assert file_path4 == 'finam/portfolio/get_stats.py'


class TestCreateMcpPythonCode:
    def test_generates_code_with_multiline_field_definitions(self, tool_factory):
        """Тест: корректно обрабатывает многострочные Field(...) определения"""
        tool = tool_factory(
            name='market_data_get_bars',
            description='Get bars',
            input_schema={
                'properties': {
                    'symbol': {
                        'type': 'string',
                        'pattern': r'^[A-Z0-9]+@[A-Z]+$',
                        'description': 'symbol в формате: SYMBOL@MIC (например, YDEX@MISX)',
                        'examples': ['YDEX@MISX', 'SBER@TQBR']
                    },
                    'start_time': {'type': 'string', 'format': 'date-time'},
                    'end_time': {'type': 'string', 'format': 'date-time'},
                    'timeframe': {'type': 'string'}
                },
                'required': ['symbol', 'start_time', 'end_time', 'timeframe'],
                'type': 'object'
            },
            output_schema=None
        )

        code = create_mcp_python_code('get_bars', tool)

        # Проверяем, что параметры корректно извлечены (без дублирования description и т.д.)
        assert 'symbol:' in code
        assert 'start_time:' in code
        assert 'end_time:' in code
        assert 'timeframe:' in code

        # НЕ должно быть сломанного синтаксиса вроде "description='symbol в формате=description='symbol"
        assert "description='symbol в формате=description=" not in code
        assert "description='symbol в формате', start_time" not in code

        # Проверяем валидность кода
        compile(code, '<string>', 'exec')

    def test_generates_valid_code_with_output_models(self, sample_tool):
        """Тест генерации валидного кода с Output моделями и model_validate"""
        code = create_mcp_python_code('get_info', sample_tool)

        # Проверяем импорты и модели
        assert 'from pydantic import BaseModel' in code
        assert 'class FinamDecimal(BaseModel):' in code
        assert 'class Position(BaseModel):' in code
        assert 'class AccountGetInfoOutput(BaseModel):' in code

        # Проверяем функцию и model_validate
        assert 'def get_info() -> AccountGetInfoOutput:' in code
        assert 'Output.model_validate(mcp.call_tool("account_get_info"))' in code
        assert sample_tool.description in code

        # Проверяем валидность и доступность docstring
        import types
        module = types.ModuleType('test_module')
        exec(compile(code, '<string>', 'exec'), module.__dict__)
        assert module.__doc__ == sample_tool.description

    def test_generates_code_with_input_parameters(self, tool_with_params):
        """Тест с входными параметрами (простые типы)"""
        code = create_mcp_python_code('get_bars', tool_with_params)

        # Проверяем параметры с новым синтаксисом union
        assert 'symbol: str' in code
        assert 'timeframe: str' in code
        assert 'count: int | None = None' in code

        # Проверяем вызов
        assert 'mcp.call_tool("market_data_get_bars", symbol=symbol, timeframe=timeframe, count=count)' in code

        # Валидность кода
        compile(code, '<string>', 'exec')

    def test_generates_none_return_when_no_output_schema(self, tool_factory):
        """Тест: возвращает None когда нет outputSchema"""
        tool = tool_factory(name='simple_tool', description='Simple tool', output_schema=None)
        code = create_mcp_python_code('simple_tool', tool)

        assert 'def simple_tool() -> None:' in code
        assert 'class Output' not in code
        compile(code, '<string>', 'exec')

    def test_with_nested_objects_in_input(self, tool_factory):
        """Тест: НЕ создает Input модель, параметры остаются как есть"""
        # Tool с вложенными объектами во входной схеме
        tool = tool_factory(
            name='orders_create',
            description='Create order',
            input_schema={
                'properties': {
                    'symbol': {'type': 'string'},
                    'order': {
                        'type': 'object',
                        'properties': {
                            'quantity': {'type': 'integer'},
                            'price': {'type': 'number'}
                        }
                    }
                },
                'required': ['symbol', 'order'],
                'type': 'object'
            },
            output_schema=None
        )

        code = create_mcp_python_code('create', tool)

        # НЕ должно быть Input модели
        assert 'class Input(BaseModel):' not in code
        # datamodel-code-generator создаёт модель Order для вложенного объекта
        assert 'def create(symbol: str, order: Order) -> None:' in code
        # Обычный вызов без model_dump
        assert 'mcp.call_tool("orders_create", symbol=symbol, order=order)' in code

        # Проверяем, что код валидный Python
        compile(code, '<string>', 'exec')

    def test_with_input_refs_generates_nested_models(self, tool_factory):
        """Тест: генерирует вложенные модели из $defs, НО не создает Input модель"""
        tool = tool_factory(
            name='test_with_refs',
            description='Test',
            input_schema={
                '$defs': {
                    'PriceInfo': {
                        'properties': {
                            'value': {'type': 'number'},
                            'currency': {'type': 'string'}
                        },
                        'type': 'object'
                    }
                },
                'properties': {
                    'price': {'$ref': '#/$defs/PriceInfo'}
                },
                'type': 'object'
            },
            output_schema=None
        )

        code = create_mcp_python_code('test_with_refs', tool)

        # Должна быть вложенная модель PriceInfo
        assert 'class PriceInfo(BaseModel):' in code
        # НЕ должно быть Input модели
        assert 'class Input(BaseModel):' not in code
        # Параметр использует тип PriceInfo напрямую
        assert 'def test_with_refs(price: PriceInfo | None = None) -> None:' in code
        # Обычный вызов
        assert 'mcp.call_tool("test_with_refs", price=price)' in code

        # Проверяем, что код валидный Python
        compile(code, '<string>', 'exec')

    def test_with_cross_refs_in_defs(self, tool_factory):
        """Тест: корректно обрабатывает $ref между моделями в $defs (например, Leg ссылается на Side)"""
        tool = tool_factory(
            name='place_order',
            description='Place order',
            input_schema={
                '$defs': {
                    'Side': {
                        'type': 'string',
                        'enum': ['SIDE_BUY', 'SIDE_SELL']
                    },
                    'Leg': {
                        'description': 'Лег для мульти лег заявки',
                        'properties': {
                            'quantity': {
                                'anyOf': [{'type': 'number'}, {'type': 'string'}],
                                'description': 'Количество'
                            },
                            'side': {
                                '$ref': '#/$defs/Side',  # Ссылка на другой $def
                                'description': 'Сторона'
                            },
                            'symbol': {
                                'description': 'Символ инструмента',
                                'type': 'string'
                            }
                        },
                        'required': ['symbol', 'quantity', 'side'],
                        'type': 'object'
                    }
                },
                'properties': {
                    'legs': {
                        'type': 'array',
                        'items': {'$ref': '#/$defs/Leg'}
                    }
                },
                'type': 'object'
            },
            output_schema=None
        )

        code = create_mcp_python_code('place_order', tool)

        # Должен быть enum Side
        assert 'class Side(Enum):' in code
        assert "SIDE_BUY = 'SIDE_BUY'" in code
        # Должна быть модель Leg, использующая Side
        assert 'class Leg(BaseModel):' in code
        assert 'side: Side' in code
        # Параметр использует list[Leg]
        assert 'legs: list[Leg] | None = None' in code
        # НЕ должно быть дубликатов классов
        assert code.count('class Side(Enum):') == 1
        assert code.count('class Leg(BaseModel):') == 1
        # НЕ должно быть класса Root
        assert 'class Root(BaseModel):' not in code

        # Проверяем, что код валидный Python
        compile(code, '<string>', 'exec')


class TestMergeImportsFunction:
    def test_merges_imports_from_same_module(self):
        """Тест: мержит импорты из одного модуля"""
        imports = [
            'from pydantic import BaseModel',
            'from pydantic import Field, constr',
            'from typing import Any'
        ]
        result = _merge_imports(imports)

        # Должен быть один импорт из pydantic со всеми элементами
        pydantic_imports = [imp for imp in result if 'pydantic' in imp]
        assert len(pydantic_imports) == 1
        assert 'BaseModel' in pydantic_imports[0]
        assert 'Field' in pydantic_imports[0]
        assert 'constr' in pydantic_imports[0]

    def test_removes_duplicate_items_in_imports(self):
        """Тест: удаляет дублирующиеся элементы в импортах"""
        imports = [
            'from pydantic import BaseModel',
            'from pydantic import BaseModel, Field'
        ]
        result = _merge_imports(imports)

        assert len(result) == 1
        # BaseModel должен встречаться один раз
        assert result[0].count('BaseModel') == 1
        assert 'Field' in result[0]

    def test_preserves_simple_imports(self):
        """Тест: сохраняет обычные импорты"""
        imports = [
            'import re',
            'from pydantic import BaseModel',
            'import json'
        ]
        result = _merge_imports(imports)

        assert 'import re' in result
        assert 'import json' in result

    def test_sorts_items_alphabetically_preserves_module_order(self):
        """Тест: сортирует элементы внутри импортов, но сохраняет порядок модулей"""
        imports = [
            'from pydantic import Field, BaseModel, constr',
            'from typing import Any'
        ]
        result = _merge_imports(imports)

        # Элементы должны быть отсортированы
        pydantic_import = [imp for imp in result if 'pydantic' in imp][0]
        assert pydantic_import == 'from pydantic import BaseModel, Field, constr'

        # Модули должны быть в порядке первого появления (pydantic -> typing)
        assert result[0].startswith('from pydantic')
        assert result[1].startswith('from typing')


class TestMergeImports:
    def test_removes_duplicate_imports(self):
        """Тест: удаляет дублирующиеся импорты"""
        input_models = """from __future__ import annotations
from pydantic import BaseModel


class Model1(BaseModel):
    pass"""

        output_models = """from __future__ import annotations
from pydantic import BaseModel


class Model2(BaseModel):
    pass"""

        result = _merge_models(input_models, output_models)

        # Должен быть только один from __future__ import
        assert result.count("from __future__ import annotations") == 1
        # Должен быть только один from pydantic import
        assert result.count("from pydantic import BaseModel") == 1
        # Импорты должны быть в начале
        assert result.startswith("from __future__ import annotations")
        # Классы должны остаться
        assert "class Model1(BaseModel):" in result
        assert "class Model2(BaseModel):" in result

    def test_removes_duplicate_classes_by_name(self):
        """Тест: удаляет дублирующиеся классы по имени (оставляет первый)"""
        input_models = """from pydantic import BaseModel


class Order(BaseModel):
    quantity: float"""

        output_models = """from pydantic import BaseModel


class Order(BaseModel):
    quantity: str"""

        result = _merge_models(input_models, output_models)

        # Должен быть только один класс Order
        assert result.count("class Order(BaseModel):") == 1
        # Должна быть версия из input (первая встреча)
        assert "quantity: float" in result
        assert "quantity: str" not in result

    def test_preserves_order_of_first_occurrence(self):
        """Тест: сохраняет порядок первого вхождения импортов"""
        input_models = """from typing import Any
from pydantic import BaseModel"""

        output_models = """from datetime import datetime
from pydantic import BaseModel
from typing import Any"""

        result = _merge_models(input_models, output_models)
        lines = [line for line in result.split("\n") if line.strip() and not line.strip().startswith("class")]

        # Должно быть 3 уникальных импорта
        assert len(lines) == 3
        assert lines[0] == "from typing import Any"
        assert lines[1] == "from pydantic import BaseModel"
        assert lines[2] == "from datetime import datetime"

    def test_handles_complex_duplicates(self):
        """Тест: корректно обрабатывает сложные случаи с дублирующимися классами"""
        input_models = """from enum import Enum
from pydantic import BaseModel


class Side(Enum):
    SIDE_BUY = 'SIDE_BUY'
    SIDE_SELL = 'SIDE_SELL'


class Leg(BaseModel):
    quantity: float"""

        output_models = """from pydantic import BaseModel


class Leg(BaseModel):
    quantity: str


class Order(BaseModel):
    symbol: str"""

        result = _merge_models(input_models, output_models)

        # Проверяем уникальность классов
        assert result.count("class Side(Enum):") == 1
        assert result.count("class Leg(BaseModel):") == 1
        assert result.count("class Order(BaseModel):") == 1

        # Leg должен быть из input (первая встреча)
        assert "quantity: float" in result
        assert "quantity: str" not in result


class TestToolHash:
    def test_hash_consistency_and_uniqueness(self, sample_tool, tool_with_params, tool_factory):
        """Тест: хэш консистентен для одного tool и уникален для разных"""
        # Одинаковые tools дают одинаковый хэш
        assert _tool_hash(sample_tool) == _tool_hash(sample_tool)

        # Разные tools дают разные хэши
        assert _tool_hash(sample_tool) != _tool_hash(tool_with_params)

        # Изменение любого параметра (даже meta) меняет хэш
        tool1 = tool_factory(name='test', description='Test', output_schema=None,
                             meta={'_fastmcp': {'tags': ['account']}})
        tool2 = tool_factory(name='test', description='Test', output_schema=None,
                             meta={'_fastmcp': {'tags': ['market_data']}})
        assert _tool_hash(tool1) != _tool_hash(tool2)


class TestMcpToCode:
    def test_creates_files_for_tools(self, sample_tool, tool_with_params, mock_config, temp_mcp_dir):
        """Тест создания файлов для инструментов"""
        with mcp_patched_environment(mock_config, temp_mcp_dir):
            mcp_to_code([sample_tool, tool_with_params])

            # Проверяем создание файлов
            assert (temp_mcp_dir / 'finam' / 'account' / 'get_info.py').exists()
            assert (temp_mcp_dir / 'finam' / 'market_data' / 'get_bars.py').exists()

            # Проверяем создание кэша
            assert (temp_mcp_dir / '.tool_cache.json').exists()

    def test_caching_skips_unchanged_tools(self, sample_tool, mock_config, temp_mcp_dir):
        """Тест: кэширование пропускает неизмененные инструменты"""
        with mcp_patched_environment(mock_config, temp_mcp_dir):
            # Первый запуск
            mcp_to_code([sample_tool])
            file_path = temp_mcp_dir / 'finam' / 'account' / 'get_info.py'
            first_mtime = file_path.stat().st_mtime

            # Второй запуск с тем же инструментом
            mcp_to_code([sample_tool])
            second_mtime = file_path.stat().st_mtime

            # Файл не должен быть перезаписан
            assert first_mtime == second_mtime

    def test_updates_changed_tools(self, mock_config, temp_mcp_dir, tool_factory):
        """Тест: обновление измененных инструментов"""
        tool_v1 = tool_factory(name='test_tool', description='Version 1', output_schema=None)
        tool_v2 = tool_factory(name='test_tool', description='Version 2', output_schema=None)

        with mcp_patched_environment(mock_config, temp_mcp_dir):
            # Первый запуск
            mcp_to_code([tool_v1])
            file_path = temp_mcp_dir / 'finam' / 'test_tool.py'
            content_v1 = file_path.read_text()

            # Второй запуск с измененным инструментом
            mcp_to_code([tool_v2])
            content_v2 = file_path.read_text()

            # Содержимое должно измениться
            assert content_v1 != content_v2
            assert 'Version 1' in content_v1
            assert 'Version 2' in content_v2

    def test_creates_init_files(self, sample_tool, tool_with_params, mock_config, temp_mcp_dir):
        """Test: creates __init__.py files in all parent directories"""
        with mcp_patched_environment(mock_config, temp_mcp_dir):
            mcp_to_code([sample_tool, tool_with_params])

            # Check __init__.py files are created
            assert (temp_mcp_dir / 'finam' / '__init__.py').exists()
            assert (temp_mcp_dir / 'finam' / 'account' / '__init__.py').exists()
            assert (temp_mcp_dir / 'finam' / 'market_data' / '__init__.py').exists()

            # Check __init__.py files are empty
            assert (temp_mcp_dir / 'finam' / '__init__.py').read_text(encoding='utf-8') == ""
            assert (temp_mcp_dir / 'finam' / 'account' / '__init__.py').read_text(encoding='utf-8') == ""

    def test_init_files_not_overwritten(self, sample_tool, mock_config, temp_mcp_dir):
        """Test: __init__.py files with content are not overwritten"""
        with mcp_patched_environment(mock_config, temp_mcp_dir):
            # Create __init__.py with custom content
            (temp_mcp_dir / 'finam').mkdir(parents=True, exist_ok=True)
            init_file = temp_mcp_dir / 'finam' / '__init__.py'
            custom_content = "# Custom init content\n"
            init_file.write_text(custom_content, encoding='utf-8')

            # Generate tool
            mcp_to_code([sample_tool])

            # Check __init__.py was not overwritten
            assert init_file.read_text(encoding='utf-8') == custom_content


class TestUtils:
    def test_tree_filters_and_shows_only_py_files(self, temp_mcp_dir):
        """Тест: tree показывает только .py файлы (кроме __init__.py) и директории"""
        # Пустая директория
        assert list(tree(temp_mcp_dir)) == []

        # Создаем разнообразную структуру
        (temp_mcp_dir / 'script.py').touch()
        (temp_mcp_dir / 'data.json').touch()
        (temp_mcp_dir / '__init__.py').touch()
        (temp_mcp_dir / 'readme.md').touch()
        (temp_mcp_dir / 'subdir').mkdir()
        (temp_mcp_dir / 'subdir' / 'module.py').touch()
        (temp_mcp_dir / 'subdir' / 'data.csv').touch()
        (temp_mcp_dir / 'subdir' / '__init__.py').touch()

        result = list(tree(temp_mcp_dir))

        # Должны быть только .py файлы (кроме __init__.py) и директории
        assert any('script.py' in line for line in result)
        assert any('subdir' in line for line in result)
        assert any('module.py' in line for line in result)

        # Не должно быть не-.py файлов и __init__.py
        assert not any('data.json' in line for line in result)
        assert not any('__init__.py' in line for line in result)
        assert not any('readme.md' in line for line in result)
        assert not any('data.csv' in line for line in result)

    def test_get_mcp_file_tree(self, temp_mcp_dir):
        """Тест: get_mcp_file_tree возвращает строковое дерево"""
        (temp_mcp_dir / 'server1').mkdir()
        (temp_mcp_dir / 'server1' / 'tool1.py').touch()

        with utils_patched_environment(temp_mcp_dir):
            result = get_mcp_file_tree()

            assert isinstance(result, str)
            assert 'server1' in result
            assert 'tool1.py' in result

    @pytest.mark.parametrize("file_setup,expected_in_result,expected_not_in_result", [
        # Валидный файл с docstring
        (
            lambda d: (d / 'finam' / 'account', 'get_info.py', '"""Получение информации"""\n'),
            ['finam.account.get_info', 'Получение информации'],
            []
        ),
        # Файл без docstring
        (
            lambda d: (d / 'finam', 'simple.py', 'async def simple():\n    pass\n'),
            ['finam.simple', 'No description available'],
            []
        ),
    ])
    def test_get_short_tool_description_valid_cases(self, temp_mcp_dir, file_setup, expected_in_result, expected_not_in_result):
        """Тест: get_short_tool_description для различных валидных случаев"""
        dir_path, file_name, content = file_setup(temp_mcp_dir)
        dir_path.mkdir(parents=True, exist_ok=True)
        tool_file = dir_path / file_name
        tool_file.write_text(content, encoding='utf-8')

        with utils_patched_environment(temp_mcp_dir):
            result = get_short_tool_description(tool_file)

            assert result is not None
            for expected in expected_in_result:
                assert expected in result
            for not_expected in expected_not_in_result:
                assert not_expected not in result

    @pytest.mark.parametrize("file_path,reason", [
        (lambda d: d / 'file.txt', "не-Python файл"),
        (lambda d: Path('/nonexistent/file.py'), "несуществующий файл"),
    ])
    def test_get_short_tool_description_returns_none(self, temp_mcp_dir, file_path, reason):
        """Тест: get_short_tool_description возвращает None для невалидных случаев"""
        path = file_path(temp_mcp_dir)
        if path.parent == temp_mcp_dir:
            path.touch()

        result = get_short_tool_description(path)
        assert result is None, f"Должен вернуть None для: {reason}"
