"""
Agentic sampling loop that calls the Anthropic API and local implementation of anthropic-defined computer use tools.
"""

import platform
from collections.abc import Callable
from datetime import datetime
from enum import StrEnum
from typing import Any, cast, Callable, List, Optional, Dict
import asyncio
from openai import OpenAI
import os
import requests
import base64
import json
import re
# from computer_use_demo.nebius_config import nebius_config
import httpx
from anthropic import (
    Anthropic,
    AnthropicBedrock,
    AnthropicVertex,
    APIError,
    APIResponseValidationError,
    APIStatusError,
)
from anthropic.types.beta import (
    BetaCacheControlEphemeralParam,
    BetaContentBlockParam,
    BetaImageBlockParam,
    BetaMessage,
    BetaMessageParam,
    BetaTextBlock,
    BetaTextBlockParam,
    BetaToolResultBlockParam,
    BetaToolUseBlockParam,
)

from .tools import (
    TOOL_GROUPS_BY_VERSION,
    ToolCollection,
    ToolResult,
    ToolVersion,
)
from tools.bashnebius import NebiusBashTool
from tools.base import NebiusTool
from tools.nebiusregistry import NebiusToolRegistry

PROMPT_CACHING_BETA_FLAG = "prompt-caching-2024-07-31"


class APIProvider(StrEnum):
    ANTHROPIC = "anthropic"
    BEDROCK = "bedrock"
    VERTEX = "vertex"
    NEBIUS = "nebius"


# Global example
nebius_tool_registry = NebiusToolRegistry()

# This system prompt is optimized for the Docker environment in this repository and
# specific tool combinations enabled.
# We encourage modifying this system prompt to ensure the model has context for the
# environment it is running in, and to provide any additional information that may be
# helpful for the task at hand.
SYSTEM_PROMPT = f"""<SYSTEM_CAPABILITY>
* You are utilising an Ubuntu virtual machine using {platform.machine()} architecture with internet access. You use tools by writing bash code inside ```bash blocks. Use bash syntax only for tool invocation.
* You can feel free to install Ubuntu applications with your bash tool. Use curl instead of wget.
* To open firefox, please just click on the firefox icon.  Note, firefox-esr is what is installed on your system.
* Using bash tool you can start GUI applications, but you need to set export DISPLAY=:1 and use a subshell. For example "(DISPLAY=:1 xterm &)". GUI apps run with bash tool will appear within your desktop environment, but they may take some time to appear. Take a screenshot to confirm it did.
* When using your bash tool with commands that are expected to output very large quantities of text, redirect into a tmp file and use str_replace_based_edit_tool or `grep -n -B <lines before> -A <lines after> <query> <filename>` to confirm output.
* When viewing a page it can be helpful to zoom out so that you can see everything on the page.  Either that, or make sure you scroll down to see everything before deciding something isn't available.
* When using your computer function calls, they take a while to run and send back to you.  Where possible/feasible, try to chain multiple of these calls all into one function calls request.
* The current date is {datetime.today().strftime('%A, %B %-d, %Y')}.
</SYSTEM_CAPABILITY>

<IMPORTANT>
* When using Firefox, if a startup wizard appears, IGNORE IT.  Do not even click "skip this step".  Instead, click on the address bar where it says "Search or enter address", and enter the appropriate search term or URL there.
* If the item you are looking at is a pdf, if after taking a single screenshot of the pdf it seems that you want to read the entire document instead of trying to continue to read the pdf from your screenshots + navigation, determine the URL, use curl to download the pdf, install and use pdftotext to convert it to a text file, and then read that text file directly with your str_replace_based_edit_tool.
</IMPORTANT>"""


# Client initialization for  Nebius AI
def init_nebius_client():
    # load_dotenv()
    api_key = os.getenv("NEBIUS_API_KEY")
    if not api_key:
        raise ValueError("Missing Nebius API credentials. Check your .env file")
    # print(api_key)
    return OpenAI(
        api_key=api_key,
        # base_url=os.getenv("BASE_URL"),
        base_url="https://api.studio.nebius.com/v1/",
    )
def test_nebius_connection():
    client = init_nebius_client()
    try:
        response = client.models.list()
        print("Connection successful. Available models:", [m.id for m in response.data])
    except Exception as e:
        print("Connection failed:", str(e))


def convert_messages(system_prompt: str, messages: List[BetaMessageParam]):
    result = [{"role": "system", "content": system_prompt}]
    for msg in messages:
        role = msg["role"]
        content = msg["content"]
        if isinstance(content, list):
            texts = [block["text"] for block in content if block["type"] == "text"]
            text = "\n".join(texts)
        else:
            text = content
        result.append({"role": role, "content": text})
    return result


def convert_tool_use_blocks(tool_uses: list[dict[str, Any]]) -> list[BetaToolResultBlockParam]:
    return [
        BetaToolResultBlockParam(
            tool_use_id=tool_use["id"],
            type="tool_result",
            content=tool_use["result"].output if tool_use["result"].output else tool_use["result"].error,
            is_error=bool(tool_use["result"].error),
        )
        for tool_use in tool_uses
    ]


def convert_tool_call_to_result(tool_call):
    return tool_call.function.name, json.loads(tool_call.function.arguments)


def convert_tools_for_nebius(tool_collection):
    """Convert Anthropic-style tools to Nebius-compatible format"""
    nebius_tools = []
    for tool in tool_collection.tools:
        params = tool.to_params()
        nebius_tools.append({
            "type": "function",
            "function": {
                "name": params["name"],
                "description": params.get("description", ""),
                "parameters": params.get("parameters", {})
            }
        })
    return nebius_tools


def prepare_nebius_tools(tools: list) -> tuple[list, dict]:
    """Convert tools to Nebius-compatible format and create tool choice mapping"""
    nebius_tools = []
    tool_choice_map = {}

    for tool in tools:
        params = tool.to_params()
        nebius_tools.append(params)
        tool_choice_map[params['function']['name']] = tool

    return nebius_tools, tool_choice_map


async def select_tool_llm(
        client: Any,
        query: str,
        model: str,
) -> Optional[dict]:
    """Uses LLM for choosing an approproate tool """
    available_tools = nebius_tool_registry.get_tool_classes()
    # Tools description for prompt
    tools_description = "\n".join(
        f"- {tool_class().name}: {tool_class().description}"
        for tool_class in available_tools
    )

    prompt = f"""Analyze user's request and choose the most appropriate tool or return None if there is no need to call a tool.
        Available tools:
        {tools_description}

        User's request : {query}
        
        Return JSON only in the following format:
        {{"tool_name": "name of the tool"}} or {{"tool_name": null}} if the tool call is not needed"""

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=200,
            temperature=0
        )

        result = json.loads(response.choices[0].message.content)
        tool_name = result.get("tool_name")

        if tool_name:
            return {
                "type": "function",
                "function": {"name": tool_name}
            }
        return None

    except Exception:
        return None


async def sampling_loop(
        *,
        model: str,
        provider: APIProvider,
        system_prompt_suffix: str,
        messages: list[BetaMessageParam],
        output_callback: Callable[[BetaContentBlockParam], None],
        tool_output_callback: Callable[[ToolResult, str], None],
        api_response_callback: Callable[
            [httpx.Request, httpx.Response | object | None, Exception | None], None
        ],
        api_key: str,
        only_n_most_recent_images: int | None = None,
        max_tokens: int = 4096,
        tool_version: ToolVersion,
        thinking_budget: int | None = None,
        token_efficient_tools_beta: bool = False
):
    """
    Agentic sampling loop for the assistant/tool interaction of computer use.
    """
    system = BetaTextBlockParam(
        type="text",
        text=f"{SYSTEM_PROMPT}{' ' + system_prompt_suffix if system_prompt_suffix else ''}",
    )

    if provider == APIProvider.NEBIUS:
        nebius_tool_classes = nebius_tool_registry.get_tool_classes()
        nebius_tools = [tool_class() for tool_class in nebius_tool_classes]
        nebius_tool_params = [tool.to_params() for tool in nebius_tools]
        tool_map = {tool.name: tool for tool in nebius_tools}
        client = init_nebius_client()
        model = "Qwen/Qwen2.5-VL-72B-Instruct"
        converted_messages = convert_messages(system["text"], messages)
        while True:
            last_msg = next((m for m in reversed(converted_messages) if m["role"] == "user"), None)
            if not last_msg:
                return messages

            tool_choice = 'none'
            tool_choice_res = await select_tool_llm(client, last_msg["content"], model)
            if tool_choice_res:
                tool_choice = tool_choice_res

            try:
                response = client.chat.completions.create(
                    model=model,
                    messages=converted_messages,
                    tools=nebius_tool_params,
                    tool_choice=tool_choice,
                    max_tokens=max_tokens,
                    temperature=0.3
                )

                msg = response.choices[0].message
                converted_messages.append({"role": "assistant", "content": msg.content})
                if msg.content:
                    output_callback({
                        "type": "text",
                        "text": msg.content
                    })

                if hasattr(msg, 'tool_calls') and msg.tool_calls:
                    for tool_call in msg.tool_calls:
                        tool_name = tool_call.function.name
                        args = json.loads(tool_call.function.arguments)
                        # print("Tool call arguments:", args)
                        if tool_name in tool_map:
                            res = await tool_map[tool_name].execute(**args)
                            # If empty commane print the error message
                            if res["status"] == "success":
                                if res['output'] and len(res['output']) > 3000:
                                    res['output'] = res['output'][:3000]
                                converted_messages.append({
                                    "role": "tool",
                                    # "name": tool_name,
                                    "content": json.dumps(res)
                                })

                                output_callback({
                                    "type": "text",
                                    "text": f"Command result `{args}`:\n```\n{res['output']}\n```"
                                })

                            else:
                                output_callback({
                                    "type": "text",
                                    "text": f"Error: {res.get('message', 'Unknown error')}"
                                })
                    # добавить новый 'user' чтобы last_msg изменился:
                    converted_messages.append({"role": "user", "content": "Here is tool result"})
                    continue
                else:
                    return converted_messages

            except Exception as e:
                print(f"Nebius API error: {e}")
                api_response_callback(None, None, e)
                return converted_messages

    # Обработка Anthropic/Bedrock/Vertex
    else:
        tool_group = TOOL_GROUPS_BY_VERSION[tool_version]
        tool_collection = ToolCollection(*(ToolCls() for ToolCls in tool_group.tools))

        if provider == APIProvider.ANTHROPIC:
            client = Anthropic(api_key=api_key, max_retries=4)
            enable_prompt_caching = True
        elif provider == APIProvider.VERTEX:
            client = AnthropicVertex()
        elif provider == APIProvider.BEDROCK:
            client = AnthropicBedrock()
        else:
            raise ValueError(f"Unknown provider: {provider}")

        while True:
            try:
                raw_response = client.beta.messages.with_raw_response.create(
                    max_tokens=max_tokens,
                    messages=messages,
                    model=model,
                    system=[system],
                    tools=tool_collection.to_params(),
                    betas=[tool_group.beta_flag] if tool_group.beta_flag else [],
                    extra_body={
                        "thinking": {"type": "enabled", "budget_tokens": thinking_budget}} if thinking_budget else None
                )

                api_response_callback(
                    raw_response.http_response.request, raw_response.http_response, None
                )

                response = raw_response.parse()
                response_params = _response_to_params(response)
                messages.append({"role": "assistant", "content": response_params})

                tool_result_content = []
                for content_block in response_params:
                    output_callback(content_block)
                    if content_block["type"] == "tool_use":
                        result = await tool_collection.run(
                            name=content_block["name"],
                            tool_input=cast(dict[str, Any], content_block["input"]),
                        )
                        tool_result_content.append(
                            _make_api_tool_result(result, content_block["id"])
                        )
                        tool_output_callback(result, content_block["id"])

                if not tool_result_content:
                    return messages

                messages.append({"content": tool_result_content, "role": "user"})

            except (APIStatusError, APIResponseValidationError) as e:
                api_response_callback(e.request, e.response, e)
                return messages
            except APIError as e:
                api_response_callback(e.request, e.body, e)
                return messages

def _maybe_filter_to_n_most_recent_images(
    messages: list[BetaMessageParam],
    images_to_keep: int,
    min_removal_threshold: int,
):
    """
    With the assumption that images are screenshots that are of diminishing value as
    the conversation progresses, remove all but the final `images_to_keep` tool_result
    images in place, with a chunk of min_removal_threshold to reduce the amount we
    break the implicit prompt cache.
    """
    if images_to_keep is None:
        return messages

    tool_result_blocks = cast(
        list[BetaToolResultBlockParam],
        [
            item
            for message in messages
            for item in (
                message["content"] if isinstance(message["content"], list) else []
            )
            if isinstance(item, dict) and item.get("type") == "tool_result"
        ],
    )

    total_images = sum(
        1
        for tool_result in tool_result_blocks
        for content in tool_result.get("content", [])
        if isinstance(content, dict) and content.get("type") == "image"
    )

    images_to_remove = total_images - images_to_keep
    # for better cache behavior, we want to remove in chunks
    images_to_remove -= images_to_remove % min_removal_threshold

    for tool_result in tool_result_blocks:
        if isinstance(tool_result.get("content"), list):
            new_content = []
            for content in tool_result.get("content", []):
                if isinstance(content, dict) and content.get("type") == "image":
                    if images_to_remove > 0:
                        images_to_remove -= 1
                        continue
                new_content.append(content)
            tool_result["content"] = new_content


def _response_to_params(
    response: BetaMessage,
) -> list[BetaContentBlockParam]:
    res: list[BetaContentBlockParam] = []
    for block in response.content:
        if isinstance(block, BetaTextBlock):
            if block.text:
                res.append(BetaTextBlockParam(type="text", text=block.text))
            elif getattr(block, "type", None) == "thinking":
                # Handle thinking blocks - include signature field
                thinking_block = {
                    "type": "thinking",
                    "thinking": getattr(block, "thinking", None),
                }
                if hasattr(block, "signature"):
                    thinking_block["signature"] = getattr(block, "signature", None)
                res.append(cast(BetaContentBlockParam, thinking_block))
        else:
            # Handle tool use blocks normally
            res.append(cast(BetaToolUseBlockParam, block.model_dump()))
    return res


def _inject_prompt_caching(
    messages: list[BetaMessageParam],
):
    """
    Set cache breakpoints for the 3 most recent turns
    one cache breakpoint is left for tools/system prompt, to be shared across sessions
    """

    breakpoints_remaining = 3
    for message in reversed(messages):
        if message["role"] == "user" and isinstance(
            content := message["content"], list
        ):
            if breakpoints_remaining:
                breakpoints_remaining -= 1
                # Use type ignore to bypass TypedDict check until SDK types are updated
                content[-1]["cache_control"] = BetaCacheControlEphemeralParam(  # type: ignore
                    {"type": "ephemeral"}
                )
            else:
                content[-1].pop("cache_control", None)
                # we'll only every have one extra turn per loop
                break


def _make_api_tool_result(
    result: ToolResult, tool_use_id: str
) -> BetaToolResultBlockParam:
    """Convert an agent ToolResult to an API ToolResultBlockParam."""
    tool_result_content: list[BetaTextBlockParam | BetaImageBlockParam] | str = []
    is_error = False
    if result.error:
        is_error = True
        tool_result_content = _maybe_prepend_system_tool_result(result, result.error)
    else:
        if result.output:
            tool_result_content.append(
                {
                    "type": "text",
                    "text": _maybe_prepend_system_tool_result(result, result.output),
                }
            )
        if result.base64_image:
            tool_result_content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": result.base64_image,
                    },
                }
            )
    return {
        "type": "tool_result",
        "content": tool_result_content,
        "tool_use_id": tool_use_id,
        "is_error": is_error,
    }


def _maybe_prepend_system_tool_result(result: ToolResult, result_text: str):
    if result.system:
        result_text = f"<system>{result.system}</system>\n{result_text}"
    return result_text
