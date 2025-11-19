"""Тесты для SimpleCodeExecutor - элегантный синхронный executor"""
import pandas as pd
import plotly.express as px
import pytest

from ai.tools.code_executor import SimpleCodeExecutor, create_code_executor_tool
from ai.tools.utils import deserialize_output


@pytest.fixture
def mock_mcp_tools(tmp_path):
    """Create mock MCP tools directory"""
    mcp_dir = tmp_path / "mcpServers"
    mcp_dir.mkdir()

    finance_dir = mcp_dir / "finance"
    finance_dir.mkdir()
    (finance_dir / "__init__.py").write_text("")

    calculator_code = '''def add(a, b): return a + b
def multiply(a, b): return a * b'''
    (finance_dir / "calculator.py").write_text(calculator_code)

    return mcp_dir


@pytest.fixture
def executor(mock_mcp_tools):
    """Create fresh executor for each test"""
    return SimpleCodeExecutor(locals={}, globals={}, mcp_dir=mock_mcp_tools)


class TestBasicExecution:
    """Базовые тесты выполнения кода"""

    def test_simple_expression(self, executor):
        """Простое выражение"""
        success, output, return_value = executor.execute("2 + 2")
        assert success is True
        assert return_value == 4

    def test_multiple_statements(self, executor):
        """Несколько выражений"""
        code = "x = 5\ny = 10\nx + y"
        success, output, return_value = executor.execute(code)
        assert success is True
        assert return_value == 15
        assert executor.locals["x"] == 5

    def test_print_output(self, executor):
        """Захват print"""
        success, output, return_value = executor.execute('print("Hello")')
        assert success is True
        assert "Hello" in output

    def test_state_persistence(self, executor):
        """Сохранение состояния между вызовами"""
        executor.execute("x = 10")
        success, _, return_value = executor.execute("x + 5")
        assert success is True
        assert return_value == 15

    def test_error_handling(self, executor):
        """Обработка ошибок"""
        success, output, _ = executor.execute("1 / 0")
        assert success is False
        assert "ZeroDivisionError" in output

    def test_syntax_error(self, executor):
        """Синтаксические ошибки"""
        success, output, _ = executor.execute("x = [1, 2")
        assert success is False
        assert "SyntaxError" in output

    def test_exception_with_traceback(self, executor):
        """Полный traceback при ошибках"""
        code = """
def buggy_function():
    return 1 / 0

buggy_function()
"""
        success, output, _ = executor.execute(code)
        assert success is False
        assert "ZeroDivisionError" in output
        assert "buggy_function" in output

    def test_no_return_value(self, executor):
        """Код без return value"""
        success, output, return_value = executor.execute("x = 42")
        assert success is True
        assert return_value is None
        assert executor.locals["x"] == 42


class TestComplexScenarios:
    """Тесты сложных сценариев"""

    def test_functions_and_classes(self, executor):
        """Определение и использование функций/классов"""
        code = """
def calculate(x, y):
    return x ** 2 + y ** 2

class Point:
    def __init__(self, x, y):
        self.x = x
        self.y = y

p = Point(3, 4)
calculate(p.x, p.y)
"""
        success, output, return_value = executor.execute(code)
        assert success is True
        assert return_value == 25

    def test_list_comprehension(self, executor):
        """List comprehension"""
        code = "[x**2 for x in range(5)]"
        success, output, return_value = executor.execute(code)
        assert success is True
        assert return_value == [0, 1, 4, 9, 16]

    def test_multiple_prints(self, executor):
        """Несколько print statements"""
        code = """
print("Line 1")
print("Line 2")
print("Line 3")
42
"""
        success, output, return_value = executor.execute(code)
        assert success is True
        assert "Line 1" in output
        assert "Line 2" in output
        assert "Line 3" in output
        assert return_value == 42

    def test_stderr_capture(self, executor):
        """Захват stderr"""
        code = """
import sys
print("Error!", file=sys.stderr)
"result"
"""
        success, output, return_value = executor.execute(code)
        assert success is True
        assert "Error!" in output
        assert return_value == "result"


class TestMCPIntegration:
    """Тесты интеграции с MCP tools"""

    def test_import_mcp_tool(self, executor):
        """Импорт MCP инструмента"""
        code = "from finance.calculator import add\nadd(5, 3)"
        success, _, return_value = executor.execute(code)
        assert success is True
        assert return_value == 8

    def test_mcp_persistence(self, executor):
        """Персистентность MCP tools между вызовами"""
        executor.execute("from finance.calculator import add")
        success, _, return_value = executor.execute("add(10, 20)")
        assert success is True
        assert return_value == 30

    def test_mcp_binding_available(self, executor):
        """MCP binding доступен в globals"""
        class MockMCP:
            def get_status(self):
                return "ready"

        executor.globals["mcp"] = MockMCP()
        success, _, return_value = executor.execute("mcp.get_status()")
        assert success is True
        assert return_value == "ready"


class TestCodeExecutorTool:
    """Тесты для tool wrapper"""

    @pytest.fixture
    def code_tool(self):
        """Code executor tool"""
        return create_code_executor_tool("test_key", "test_account")

    def test_successful_execution(self, code_tool):
        """Успешное выполнение"""
        content, artifact = code_tool.func(code="2 + 2")
        assert "✅" in content
        assert artifact[1] == 4

    def test_failed_execution(self, code_tool):
        """Ошибка выполнения"""
        content, artifact = code_tool.func(code="1 / 0")
        assert "❌" in content
        assert "ZeroDivisionError" in content

    def test_plotly_serialization(self, code_tool):
        """Сериализация Plotly"""
        fig_expected = px.bar(x=["a", "b", "c"], y=[1, 3, 2])
        code = 'import plotly.express as px\npx.bar(x=["a", "b", "c"], y=[1, 3, 2])'

        content, artifact = code_tool.func(code=code)
        assert "✅" in content
        assert artifact is not None

        output_type, output_data = artifact
        assert output_type == "plotly_figure"

        fig_real = deserialize_output(output_type, output_data)
        assert fig_expected == fig_real

    def test_dataframe_serialization(self, code_tool):
        """Сериализация DataFrame"""
        df_expected = pd.DataFrame({"A": [1, 2, 3], "B": [4, 5, 6]})
        code = 'import pandas as pd\npd.DataFrame({"A": [1, 2, 3], "B": [4, 5, 6]})'

        content, artifact = code_tool.func(code=code)
        assert "✅" in content

        output_type, output_data = artifact
        assert output_type == "pandas"

        df_real = deserialize_output(output_type, output_data)
        pd.testing.assert_frame_equal(df_expected, df_real)
