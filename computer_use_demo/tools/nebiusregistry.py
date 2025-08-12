# tools/nebius_registry.py
from typing import Dict, Type
from .base import NebiusTool
from .bashnebius import NebiusBashTool
from .computernebius import NebiusComputerTool
from .buggysitenebius import NebiusFetchWebpageTool
# from .editnebius import NebiusEditTool


class NebiusToolRegistry:
    _tools: Dict[str, Type[NebiusTool]] = {
        'execute_bash': NebiusBashTool,
        'computer_control': NebiusComputerTool,
        # 'file_editor': NebiusEditTool,
        "fetch_webpage": NebiusFetchWebpageTool,
    }

    @classmethod
    def get_tool_classes(cls):
        return list(cls._tools.values())

    @classmethod
    def create_tool(cls, name: str) -> NebiusTool:
        if name in cls._tools:
            return cls._tools[name]()
        raise ValueError(f"Tool {name} not registered")


