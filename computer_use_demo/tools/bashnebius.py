import asyncio
import os
from typing import Any, Dict, Optional

# from .base import ToolError, ToolResult
from tools.base import NebiusTool

class NebiusBashTool(NebiusTool):
    """
    Bash Tool for Nebius AI API.
    1. Tools description is modified for Nebius (to_params)
    2. Inout and output data structure
    3. Errors handling according to Nebius style
    """

    def __init__(self):
        super().__init__()
        self._session = None
        self.name = "execute_bash"
        self.description = "Run a bash command and return the output"
        self.command = "/bin/bash"
        self._timeout = 120.0
        self._sentinel = "<<exit>>"

    def _get_parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "The bash command to execute"},
                "restart_session": {"type": "boolean",
                                    "default": False}
            },
            "required": ["command"]
        }

    async def execute(self, **kwargs) -> Dict[str, str]:
        command = kwargs.get("command", "")
        restart = kwargs.get("restart_session", False)

        # Standard format
        response = {
            "status": "success",  # or "error" if we have problems
            "command": command,  # original command for logs
            "output": "",  # stdout
            "error": "",  # stderr
            "exit_code": 0,
            "message": ""  # additional message (for errors)
        }

        # Dangferous commands check
        blacklist = ["rm -rf", "dd", "shutdown", "mkfs", "> /dev", ":(){:|:&};:"]
        if any(cmd in command for cmd in blacklist):
            response.update({
                "status": "error",
                "message": "Dangerous command blocked by security policy"
            })
            return response

        # Empty line check
        if not command.strip():
            response.update({
                "status": "error",
                "message": "Empty command provided"
            })
            return response

        try:
            if restart or self._session is None:
                await self._restart_session()

            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=1024 * 1024
            )

            stdout, stderr = await process.communicate()

            response.update({
                "output": stdout.decode("utf-8", errors="replace").strip(),
                "error": stderr.decode("utf-8", errors="replace").strip(),
                "exit_code": process.returncode
            })

            # If the command contains error
            if process.returncode != 0:
                response.update({
                    "status": "error",
                    "message": f"Command failed with exit code {process.returncode}"
                })

        except Exception as e:
            response.update({
                "status": "error",
                "message": f"Execution failed: {str(e)}",
                "exit_code": -1
            })

        return response

    async def _restart_session(self):
        if self._session:
            self._session.terminate()
        self._session = None

    # async def _execute_command(self, command: str) -> Dict[str, str]:
    #     """Command execution with timeout"""
    #     try:
    #         # Command send
    #         self._session.stdin.write(f"{command}; echo '{self._sentinel}'\n".encode())
    #         await self._session.stdin.drain()
    #
    #         # Output read with timeout
    #         async with asyncio.timeout(self._timeout):
    #             output = await self._read_until_sentinel(self._session.stdout)
    #             error = await self._read_until_sentinel(self._session.stderr)
    #
    #         return {
    #             "output": output.replace(self._sentinel, "").strip(),
    #             "error": error.replace(self._sentinel, "").strip()
    #         }
    #
    #     except asyncio.TimeoutError:
    #         raise RuntimeError(f"Command was not executed within  {self._timeout} seconds")
    #
    # async def _read_until_sentinel(self, stream: asyncio.StreamReader) -> str:
    #     """Read until sentinel"""
    #     buffer = []
    #     while True:
    #         line = await stream.readline()
    #         if not line:
    #             break
    #         decoded = line.decode().strip()
    #         if self._sentinel in decoded:
    #             buffer.append(decoded.replace(self._sentinel, ""))
    #             break
    #         buffer.append(decoded)
    #     return "\n".join(buffer)