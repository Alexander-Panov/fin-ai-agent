import ast
import contextlib
import io
import sys
import traceback
from pathlib import Path
from typing import Any

from langchain.tools import tool

from ai.mcp_client import MCPBinding
from src.ai.tools.utils import serialize_output
from config import settings


class SimpleCodeExecutor:
    """
    Elegant Python code executor with state persistence.

    Executes code in a persistent environment where variables survive
    between runs, automatically capturing the last expression as return value.

    NOTE: Not sandboxed - use only with trusted code.
    """

    def __init__(self, locals: dict[str, Any], globals: dict[str, Any], mcp_dir: Path = settings.MCP_SERVERS_DIR):
        """Initialize executor with persistent state and MCP tools access."""
        if mcp_dir not in sys.path:
            sys.path.insert(0, str(mcp_dir))

        self.globals = globals
        self.locals = locals

        if 'mcp' in globals:
            import builtins
            builtins.mcp = globals['mcp']

    def execute(self, code: str) -> tuple[bool, str, Any]:
        """
        Execute Python code and capture output.

        Returns:
            (success, output, return_value) - Last expression becomes return value
        """
        stdout, stderr = io.StringIO(), io.StringIO()

        try:
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                # Parse and check if last line is an expression
                tree = ast.parse(code)
                last_is_expr = tree.body and isinstance(tree.body[-1], ast.Expr)

                # Wrap last expression to capture its value
                if last_is_expr:
                    lines = code.rstrip().split("\n")
                    code = "\n".join(lines[:-1] + [f"__result__ = {lines[-1]}"])

                # Execute with error handling inside user code
                exec_ns = {**self.globals, **self.locals}
                exec(code, exec_ns)

                # Update persistent state (skip internals)
                self.locals.update({k: v for k, v in exec_ns.items()
                                   if not k.startswith("__") and k not in self.globals})

                # Extract return value
                return_value = exec_ns.get("__result__") if last_is_expr else None
                output = (stdout.getvalue() + stderr.getvalue()).strip()

                return True, output, return_value

        except Exception as e:
            error_output = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
            return False, error_output, None


def create_code_executor_tool(finam_api_key: str, finam_account_id: str):
    """Создаёт tool для выполнения кода с MCP binding"""
    # Создаём binding один раз
    mcp_binding = MCPBinding(finam_api_key, finam_account_id)
    code_executor = SimpleCodeExecutor(
        locals={},
        globals={"mcp": mcp_binding}
    )

    @tool(response_format="content_and_artifact")
    def run_python_code(code: str) -> tuple[str, list[tuple[str, Any]] | None]:
        """Run Python code (supports async/await)"""
        success, exec_output, return_value = code_executor.execute(code)

        result = '✅' if success else '❌'
        if exec_output:
            result += ' ' + exec_output

        artifacts = None
        if return_value is not None:
            # Сериализуем результаты для возможности сохранения в State графа
            output = return_value if isinstance(return_value, tuple) else [return_value]
            artifacts = [serialize_output(elem) for elem in output]

        return result, artifacts

    return run_python_code


