from typing import Literal, TypedDict, Optional, Dict, Any
from tools.base import NebiusTool
import httpx


class Nebius(NebiusTool):
    """Tool for fetching webpage content"""
    def __init__(self):
        super().__init__()
        self.name = "fetch_webpage"
        self.description = "Fetches HTML content of a webpage for analysis"

    async def execute(self, **kwargs) -> Dict[str, Any]:
        """Fetches HTML content of a webpage"""
        url = kwargs.get("url", "")
        async with httpx.AsyncClient() as client:
            try:
                response = await client.get(url, timeout=10.0)
                return {
                    "status": "success",
                    "output": response.text,
                    "command": url
                }
            except Exception as e:
                return {
                    "status": "error",
                    "message": f"Failed to fetch page: {str(e)}"
                }

    def _get_parameters(self) -> Dict[str, Any]:
        """Returns tool specification for LLM"""
        return {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "URL of the webpage to fetch"
                    }
                },
                "required": ["url"]
            }