from collections import defaultdict
from pathlib import Path
from typing import Any, Literal, Dict, get_args

from tools.base import NebiusTool
import os
import asyncio
import shutil

Command_20250124 = Literal[
    "view",
    "create",
    "str_replace",
    "insert",
    "undo_edit",
]

Command_20250429 = Literal[
    "view",
    "create",
    "str_replace",
    "insert",
]
SNIPPET_LINES: int = 4


class NebiusEditTool(NebiusTool):
    def __init__(self):
        super().__init__()
        self.name = "file_editor"
        self.description = "Редактирование и просмотр файлов"
        self._history = {}  # path: [versions]

    def _get_parameters(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "enum": ["view", "edit", "create", "delete"],
                    "description": "Команда"
                },
                "path": {
                    "type": "string",
                    "description": "Путь к файлу (должен быть абсолютным)"
                },
                "content": {
                    "type": "string",
                    "description": "Содержимое для записи"
                },
                "start_line": {
                    "type": "integer",
                    "description": "Начальная строка (для view)"
                },
                "end_line": {
                    "type": "integer",
                    "description": "Конечная строка (для view)"
                },
                "search": {
                    "type": "string",
                    "description": "Текст для поиска (для edit)"
                },
                "replace": {
                    "type": "string",
                    "description": "Текст для замены (для edit)"
                }
            },
            "required": ["command", "path"]
        }

    async def execute(self, **kwargs) -> Dict[str, Any]:
        command = kwargs.get("command")
        path = kwargs.get("path")

        if not path:
            return {"error": "Не указан путь к файлу"}

        try:
            path = os.path.abspath(path)
            self._validate_path(path)

            if command == "view":
                return await self._view_file(
                    path,
                    kwargs.get("start_line"),
                    kwargs.get("end_line")
                )
            elif command == "edit":
                return await self._edit_file(
                    path,
                    kwargs.get("search"),
                    kwargs.get("replace"),
                    kwargs.get("content")
                )
            elif command == "create":
                return await self._create_file(
                    path,
                    kwargs.get("content", "")
                )
            elif command == "delete":
                return await self._delete_file(path)
            else:
                return {"error": f"Unknown command: {command}"}
        except Exception as e:
            return {"error": str(e)}

    def _validate_path(self, path: str):
        """Проверка безопасности пути"""
        if not os.path.isabs(path):
            raise ValueError("Путь должен быть абсолютным")

        # Запрещаем доступ к системным директориям
        forbidden_prefixes = ["/bin", "/etc", "/root", "/sys", "/proc"]
        if any(path.startswith(p) for p in forbidden_prefixes):
            raise PermissionError("Доступ к системным файлам запрещен")

    async def _view_file(self, path: str, start_line: int = None, end_line: int = None) -> Dict[str, Any]:
        if not os.path.exists(path):
            return {"error": "Файл не существует"}

        if os.path.isdir(path):
            return await self._view_directory(path)

        with open(path, "r", encoding="utf-8") as f:
            content = f.read()

        if start_line is not None or end_line is not None:
            lines = content.splitlines()
            start = max(0, start_line or 0)
            end = min(len(lines), end_line or len(lines))
            content = "\n".join(lines[start:end])

        return {
            "success": True,
            "content": content,
            "lines": len(content.splitlines()),
            "size": len(content)
        }

    async def _view_directory(self, path: str) -> Dict[str, Any]:
        proc = await asyncio.create_subprocess_exec(
            "ls", "-la", path,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await proc.communicate()

        if proc.returncode != 0:
            return {"error": stderr.decode("utf-8")}

        return {
            "success": True,
            "content": stdout.decode("utf-8"),
            "is_directory": True
        }

    async def _edit_file(self, path: str, search: str = None, replace: str = None, content: str = None) -> Dict[
        str, Any]:
        # Сохраняем предыдущую версию
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                self._history.setdefault(path, []).append(f.read())

        if content is not None:
            new_content = content
        elif search is not None:
            with open(path, "r", encoding="utf-8") as f:
                old_content = f.read()
            new_content = old_content.replace(search, replace or "")
        else:
            return {"error": "Не указаны параметры для редактирования"}

        with open(path, "w", encoding="utf-8") as f:
            f.write(new_content)

        return {
            "success": True,
            "path": path,
            "changes": len(self._history.get(path, []))
        }

    async def _create_file(self, path: str, content: str = "") -> Dict[str, Any]:
        if os.path.exists(path):
            return {"error": "Файл уже существует"}

        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content or "")

        return {"success": True, "path": path}

    async def _delete_file(self, path: str) -> Dict[str, Any]:
        if not os.path.exists(path):
            return {"error": "File does not exist"}

        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)

        return {"success": True, "path": path}