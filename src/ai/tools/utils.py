from typing import Any, Literal

import pandas as pd
from langchain_core.messages import ToolMessage, ToolCall
from langgraph.prebuilt import ToolNode, ToolRuntime
from plotly.graph_objs import Figure


def serialize_output(output: Any) -> tuple[str, Any]:
    if isinstance(output, pd.DataFrame) | isinstance(output, pd.Series):
        return ("pandas", output.to_json(orient='split')) if not output.empty else ("none", None)
    elif isinstance(output, Figure):
        return "plotly_figure", output.to_json()
    elif not output:
        return "none", None
    else:
        return "default", output


def deserialize_output(output_type: str, output: Any) -> Any:
    if output_type == "plotly_figure":
        import plotly.io as pio
        return pio.from_json(output)
    elif output_type == "pandas":
        import json
        from io import StringIO
        data = json.loads(output)
        # Проверяем, есть ли ключ 'name' - если да, это Series
        if 'name' in data:
            return pd.read_json(StringIO(output), orient='split', typ='series')
        return pd.read_json(StringIO(output), orient='split')
    return output
