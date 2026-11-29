"""A vault's name and port are its own, and a tool the capability did not grant does not exist."""

import anyio
import pytest

import config
from models import access_modes
from tools import wiki_tools


def _tool_names(arguments: list[str]):
    server_context, _transport = config.parse_contexts(arguments)
    server = wiki_tools.build_server(server_context)

    return {tool.name for tool in anyio.run(server.list_tools)}


def test_two_vaults_derive_two_different_names_and_ports(tmp_path):
    first, second = tmp_path / "banking-notes", tmp_path / "phd"
    for path in (first, second):
        path.mkdir()
    assert config.derive_vault_name(first) == "banking-notes"
    assert config.derive_vault_name(second) == "phd"
    assert config.derive_port(first) != config.derive_port(second)


def test_a_derived_port_is_stable_and_never_collides_with_the_ui_range(tmp_path):
    low, high = config.MCP_PORT_RANGE
    port = config.derive_port(tmp_path)
    assert port == config.derive_port(tmp_path)
    assert low <= port <= high
    assert port > 19999                       # serve.py's dashboard range ends here


def test_a_name_survives_punctuation_in_the_folder(tmp_path):
    awkward = tmp_path / "My Notes (2026)!"
    awkward.mkdir()
    assert config.derive_vault_name(awkward) == "my-notes-2026"


def test_read_mode_registers_no_tool_that_writes(vault):
    names = _tool_names(["--vault", str(vault), "--mode", "read"])
    assert "note_read" in names
    for forbidden in ("note_append", "note_create", "note_edit", "tag_set", "vault_scan", "run_command"):
        assert forbidden not in names


def test_the_shell_is_absent_from_every_mode_but_unrestricted(vault):
    for mode in ("read", "assist", "file", "full"):
        assert "run_command" not in _tool_names(["--vault", str(vault), "--mode", mode])
    assert "run_command" in _tool_names(["--vault", str(vault), "--mode", "unrestricted"])


def test_write_access_does_not_carry_the_tag_writers(vault):
    names = _tool_names(["--vault", str(vault), "--capabilities", "read,search,write"])
    assert "note_append" in names
    assert "tag_set" not in names


def test_a_vault_without_a_local_skill_is_refused_by_name(tmp_path):
    bare = tmp_path / "bare"
    bare.mkdir()
    with pytest.raises(SystemExit):
        config.parse_contexts(["--vault", str(bare), "--mode", "read"])


def test_the_committed_settings_decide_when_no_mode_is_passed(vault):
    (vault / ".wiki" / "wiki-config.json").write_text('{"mcp_capabilities": "read"}', encoding="utf-8")
    names = _tool_names(["--vault", str(vault)])
    assert "note_append" not in names


def test_every_capability_has_a_registrar(vault):
    server_context, _transport = config.parse_contexts(["--vault", str(vault), "--mode", "unrestricted"])
    server = wiki_tools.build_server(server_context)
    assert set(access_modes.CAPABILITIES) == set(access_modes.MODES["unrestricted"])
    assert len(anyio.run(server.list_tools)) >= len(access_modes.CAPABILITIES)


def _read_instructions(arguments: list[str]) -> str:
    server_context, _transport = config.parse_contexts(arguments)

    return wiki_tools.build_server(server_context).instructions


def test_a_server_that_cannot_write_says_so_before_the_first_call(vault):
    """A read-only model spent a whole turn asking itself whether some read tool had a side effect."""

    instructions = _read_instructions(["--vault", str(vault), "--mode", "read"])
    assert "cannot write" in instructions
    assert "append" not in instructions


def test_a_server_that_can_write_keeps_the_additive_rule(vault):
    instructions = _read_instructions(["--vault", str(vault), "--mode", "full"])
    assert "Writes are additive" in instructions
    assert "cannot write" not in instructions


def _read_tool_description(arguments: list[str],
                           tool_name: str) -> str:
    server_context, _transport = config.parse_contexts(arguments)
    server = wiki_tools.build_server(server_context)
    tools = {tool.name: tool for tool in anyio.run(server.list_tools)}

    return tools[tool_name].description


def test_a_read_only_server_says_so_in_the_tool_the_model_calls_first(vault):
    """One client never shows a model the server instructions, so the sentence has to live in a tool description too."""

    assert "cannot write" in _read_tool_description(["--vault", str(vault), "--mode", "read"], "vault_status")


def test_a_writing_server_does_not_claim_to_be_read_only(vault):
    assert "cannot write" not in _read_tool_description(["--vault", str(vault), "--mode", "full"], "vault_status")
