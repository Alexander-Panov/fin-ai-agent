from unittest.mock import patch

import pytest

from ai.tools.mcp_tools import list_tool, read_tool


@pytest.fixture
def mock_mcp_dir(tmp_path):
    """Создаем временную структуру директорий для тестирования"""
    server_dir = tmp_path / "test_server"
    server_dir.mkdir()

    (server_dir / "tool1.py").write_text('"""Tool 1 description"""')
    (server_dir / "tool2.py").write_text('"""Tool 2 description"""')

    sub_dir = server_dir / "sub"
    sub_dir.mkdir()
    (sub_dir / "tool3.py").write_text('"""Tool 3 description"""')

    return tmp_path


@pytest.fixture
def patch_mcp_dir(mock_mcp_dir):
    """Патчит MCP_SERVERS_DIR"""
    with patch("ai.tools.mcp_tools.MCP_SERVERS_DIR", mock_mcp_dir):
        yield mock_mcp_dir


@pytest.fixture
def mock_get_short_description():
    """Мокает get_short_tool_description"""
    with patch("ai.tools.mcp_tools.get_short_tool_description") as mock:
        mock.side_effect = lambda p: f"{p.parent.name}.{p.stem}\nDescription: {p.stem} desc"
        yield mock


class TestListTools:
    def test_list_tools_root(self, patch_mcp_dir, mock_get_short_description):
        """Тест получения списка всех инструментов из корня"""
        result = list_tool.invoke({"path": "/"})

        assert "test_server.tool1" in result
        assert "test_server.tool2" in result
        assert mock_get_short_description.call_count == 3

    def test_list_tools_subdir(self, patch_mcp_dir, mock_get_short_description):
        """Тест получения списка инструментов из поддиректории"""
        result = list_tool.invoke({"path": "/test_server/sub"})

        assert "sub.tool3" in result
        assert mock_get_short_description.call_count == 1

    def test_list_tools_nonexistent_dir(self, patch_mcp_dir):
        """Тест обработки несуществующей директории"""
        result = list_tool.invoke({"path": "/nonexistent"})
        assert "not found" in result

    def test_list_tools_empty_result(self, tmp_path):
        """Тест когда инструменты не найдены"""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()

        with patch("ai.tools.mcp_tools.MCP_SERVERS_DIR", empty_dir):
            result = list_tool.invoke({"path": "/"})
            assert "No tools found" in result

    def test_list_tools_ignores_pycache(self, patch_mcp_dir, mock_get_short_description):
        """Тест игнорирования __pycache__"""
        pycache_dir = patch_mcp_dir / "test_server" / "__pycache__"
        pycache_dir.mkdir()
        (pycache_dir / "cached.py").write_text("# cached")

        list_tool.invoke({"path": "/"})

        for call in mock_get_short_description.call_args_list:
            assert "__pycache__" not in str(call[0][0])

    def test_list_tools_ignores_init(self, patch_mcp_dir, mock_get_short_description):
        """Тест игнорирования __init__.py файлов"""
        (patch_mcp_dir / "test_server" / "__init__.py").write_text("# init file")
        (patch_mcp_dir / "test_server" / "sub" / "__init__.py").write_text("# sub init")

        list_tool.invoke({"path": "/"})

        for call in mock_get_short_description.call_args_list:
            assert call[0][0].name != "__init__.py"


class TestReadTools:
    def test_read_tools_single_dot_separator(self, patch_mcp_dir):
        """Тест чтения одного инструмента с разделителем ."""
        result = read_tool.invoke({"tool_name": "test_server.tool1"})

        assert "=== test_server.tool1 ===" in result
        assert "Tool 1 description" in result

    def test_read_tools_single_slash_separator(self, patch_mcp_dir):
        """Тест чтения одного инструмента с разделителем /"""
        result = read_tool.invoke({"tool_name": "test_server/tool1"})

        assert "=== test_server/tool1 ===" in result
        assert "Tool 1 description" in result

    def test_read_tools_multiple_mixed_separators(self, patch_mcp_dir):
        """Тест чтения нескольких инструментов с разными разделителями"""
        result = read_tool.invoke({"tool_name": ["test_server.tool1", "test_server/sub/tool3"]})

        assert "=== test_server.tool1 ===" in result
        assert "=== test_server/sub/tool3 ===" in result
        assert "Tool 1 description" in result
        assert "Tool 3 description" in result

    def test_read_tools_nonexistent(self, patch_mcp_dir):
        """Тест обработки несуществующего инструмента"""
        result = read_tool.invoke({"tool_name": "test_server.nonexistent"})
        assert "not found" in result

    def test_read_tools_file_error(self, patch_mcp_dir):
        """Тест обработки ошибки чтения файла"""
        with patch("pathlib.Path.read_text", side_effect=PermissionError("Access denied")):
            result = read_tool.invoke({"tool_name": "test_server.tool1"})

            assert "Error reading" in result
            assert "Access denied" in result

    def test_read_tools_with_py_extension(self, patch_mcp_dir):
        """Тест чтения инструмента с расширением .py в имени"""
        result = read_tool.invoke({"tool_name": "test_server/sub/tool3.py"})

        assert "=== test_server/sub/tool3.py ===" in result
        assert "Tool 3 description" in result

