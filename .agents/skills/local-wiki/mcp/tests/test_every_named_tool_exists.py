"""A message that names a tool must name one this server has. A model told to call a tool that does not exist has nowhere to go.

The server was built from a general file-tools chassis, and its refusals kept the chassis' tool
names: a model that read a folder by mistake was told `fix: list_directory(path=...)`.
"""

import ast
import re
from pathlib import Path

import anyio

import config
from tools import wiki_tools

PACKAGE = Path(__file__).resolve().parents[1]
# A call written into a string: a snake_case name of two words or more, followed by an open bracket.
NAMED_CALL = re.compile(r"\b([a-z]+(?:_[a-z]+)+)\(")


# The same call with its bracket contents, and a keyword written inside them.
NAMED_CALL_WITH_ARGUMENTS = re.compile(r"\b([a-z]+(?:_[a-z]+)+)\(([^()]*)\)")
KEYWORD = re.compile(r"\b([a-z_]+)=")
# An option offered on its own, outside any call: `ignore_case=true`.
LOOSE_OPTION = re.compile(r"\b([a-z_]+)=(?:true|false)\b")


def _list_tool_parameters(vault: Path) -> dict[str, set[str]]:
    server_context, _transport = config.parse_contexts(["--vault", str(vault), "--mode", "unrestricted"])
    tools = anyio.run(wiki_tools.build_server(server_context).list_tools)
    parameters = {tool.name: set(tool.input_schema.get("properties", {})) for tool in tools}

    return parameters


def _list_registered_tools(vault: Path) -> set[str]:
    return set(_list_tool_parameters(vault))


def _list_string_literals(path: Path) -> list[tuple[int, str]]:
    return [(node.lineno, node.value) for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
            if isinstance(node, ast.Constant) and isinstance(node.value, str)]


def _list_calls_named_in_strings(path: Path) -> list[tuple[int, str]]:
    """Every call spelled inside a string literal. An f-string's `{expression}` is code, not text, and is skipped."""

    named = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            named += [(node.lineno, name) for name in NAMED_CALL.findall(node.value)]

    return named


def test_every_tool_a_message_names_is_registered(vault):
    registered = _list_registered_tools(vault)
    unknown = [f"{path.relative_to(PACKAGE)}:{line}: {name}"
               for path in sorted(PACKAGE.rglob("*.py"))
               if "tests" not in path.parts and "__pycache__" not in path.parts
               for line, name in _list_calls_named_in_strings(path)
               if name not in registered]
    assert unknown == []


def test_every_argument_a_message_suggests_is_a_parameter_of_that_tool(vault):
    """An empty search said `include_ignored=true searches them too`. No tool here takes include_ignored."""

    parameters = _list_tool_parameters(vault)
    every_parameter = set().union(*parameters.values())
    unknown = []
    for path in sorted(PACKAGE.rglob("*.py")):
        if "tests" in path.parts or "__pycache__" in path.parts:
            continue
        for line, text in _list_string_literals(path):
            for name, arguments in NAMED_CALL_WITH_ARGUMENTS.findall(text):
                unknown += [f"{path.relative_to(PACKAGE)}:{line}: {name}({keyword}=)"
                            for keyword in KEYWORD.findall(arguments)
                            if name in parameters and keyword not in parameters[name]]
            unknown += [f"{path.relative_to(PACKAGE)}:{line}: {option}= on its own"
                        for option in LOOSE_OPTION.findall(text) if option not in every_parameter]
    assert unknown == []
