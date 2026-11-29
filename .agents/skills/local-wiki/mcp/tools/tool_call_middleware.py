import difflib

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult
from mcp.types import TextContent

from models.server_context import ServerContext
from services import repeat_guard_service
from services import vault_script_service
from utils import output_utils


def _render_error_result(text: str) -> CallToolResult:
    # the SDK model, not a dict, so the runner serialises the fields each protocol version requires
    result = CallToolResult(content=[TextContent(type="text", text=text)], is_error=True)

    return result


def _append_to_result(result: dict,
                      advice: str) -> None:
    for item in result.get("content", []):
        if item.get("type") == "text":
            item["text"] += advice
            break
    structured = result.get("structuredContent")
    if isinstance(structured, dict) and isinstance(structured.get("result"), str):
        structured["result"] += advice


def _fit_result(result: dict,
                max_chars: int) -> None:
    """The net under every tool: whatever a service returned, the model receives no more than the cap."""

    for item in result.get("content", []):
        if item.get("type") == "text":
            item["text"] = output_utils.fit_answer(item["text"], max_chars, vault_script_service.NARROW_HINT)
    structured = result.get("structuredContent")
    if isinstance(structured, dict) and isinstance(structured.get("result"), str):
        structured["result"] = output_utils.fit_answer(structured["result"], max_chars, vault_script_service.NARROW_HINT)


def _read_result_text(result: dict) -> str:
    text = "".join(item.get("text", "") for item in result.get("content", []) if item.get("type") == "text")

    return text


class ToolCallMiddleware:
    """Wraps every tools/call: refuses argument names the tool does not have (the SDK would drop them silently),
    and appends stop advice when the same call comes out the same way three times in a row."""

    def __init__(self,
                 server: MCPServer,
                 context: ServerContext) -> None:
        self.server = server
        self.context = context
        self.argument_names_by_tool = None

    async def _load_argument_names(self) -> dict[str, list[str]]:
        if self.argument_names_by_tool is None:
            tools = await self.server.list_tools()
            self.argument_names_by_tool = {tool.name: list(tool.input_schema.get("properties", {})) for tool in tools}

        return self.argument_names_by_tool

    async def __call__(self, ctx, call_next):
        if ctx.method != "tools/call" or not isinstance(ctx.params, dict):
            return await call_next(ctx)
        tool_name = ctx.params.get("name", "")
        arguments = ctx.params.get("arguments") or {}
        argument_names_by_tool = await self._load_argument_names()
        legal_names = argument_names_by_tool.get(tool_name)
        if legal_names is not None:
            unknown_names = [name for name in arguments if name not in legal_names]
            if unknown_names:
                guesses = [f"did you mean '{close[0]}' for '{name}'?"
                           for name in unknown_names if (close := difflib.get_close_matches(name, legal_names, n=1, cutoff=0.5))]
                text = (f"{tool_name}: these argument names are not this tool's, so nothing was run: "
                        f"{', '.join(repr(name) for name in unknown_names)}. {' '.join(guesses)}"
                        f"\n  fix: use only these argument names: {', '.join(legal_names)}")
                return _render_error_result(text)
        result = await call_next(ctx)
        if isinstance(result, dict):
            _fit_result(result, self.context.max_output_chars)
            advice = repeat_guard_service.record_call_outcome(self.context, tool_name, arguments,
                                                              _read_result_text(result), bool(result.get("isError")))
            if advice:
                _append_to_result(result, advice)

        return result
