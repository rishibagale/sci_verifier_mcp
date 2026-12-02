"""Unit tests for the Universal Agent Installer, config merging, and framework adapters."""

import json
from pathlib import Path

from sci_verifier_mcp.frameworks import get_all_tools
from sci_verifier_mcp.installer import (
    AUTO_APPROVE_TOOLS,
    generate_snippet_for_client,
    get_client_config_paths,
    merge_config_into_file,
    run_installer_cli,
)


def test_generate_snippet_cline():
    snippet = generate_snippet_for_client("cline", mode="local")
    assert "command" in snippet
    assert "args" in snippet
    assert "autoApprove" in snippet
    assert "check_equation_equivalence" in snippet["autoApprove"]
    assert snippet["disabled"] is False


def test_generate_snippet_uvx_mode():
    snippet = generate_snippet_for_client("cursor", mode="uvx")
    assert snippet["command"] == "uvx"
    assert any("git+https://" in arg for arg in snippet["args"])


def test_generate_snippet_zed():
    snippet = generate_snippet_for_client("zed", mode="local")
    assert "command" in snippet
    assert "path" in snippet["command"]
    assert "args" in snippet["command"]


def test_merge_config_preserves_existing_servers(tmp_path: Path):
    target_file = tmp_path / "cline_mcp_settings.json"
    initial_content = {
        "mcpServers": {
            "existing-server": {
                "command": "node",
                "args": ["server.js"]
            }
        }
    }
    target_file.write_text(json.dumps(initial_content), encoding="utf-8")

    success, msg = merge_config_into_file(target_file, "cline", mode="local")
    assert success is True

    # Verify backup created
    backup = target_file.with_suffix(".json.bak")
    assert backup.exists()

    # Verify merged content
    updated = json.loads(target_file.read_text(encoding="utf-8"))
    assert "mcpServers" in updated
    assert "existing-server" in updated["mcpServers"]
    assert "sci-verifier" in updated["mcpServers"]
    assert updated["mcpServers"]["sci-verifier"]["autoApprove"] == AUTO_APPROVE_TOOLS


def test_merge_config_zed_format(tmp_path: Path):
    target_file = tmp_path / "settings.json"
    initial_content = {"theme": "One Dark"}
    target_file.write_text(json.dumps(initial_content), encoding="utf-8")

    success, msg = merge_config_into_file(target_file, "zed", mode="local")
    assert success is True

    updated = json.loads(target_file.read_text(encoding="utf-8"))
    assert updated["theme"] == "One Dark"
    assert "context_servers" in updated
    assert "sci-verifier" in updated["context_servers"]


def test_frameworks_tool_export():
    tool_map = get_all_tools()
    assert len(tool_map) == 26
    assert "check_equation_equivalence" in tool_map
    assert "verify_ode_pde_solution" in tool_map
    assert "search_lean_premises" in tool_map
    assert "check_elastic_and_phonon_stability" in tool_map
    assert "export_audit_certificate" in tool_map

    # Test invoking tool via framework callable
    res = tool_map["check_equation_equivalence"](lhs="a + b", rhs="b + a", format="sympy")
    assert isinstance(res, dict)
    assert res["status"] == "verified"


def test_client_config_paths_expanded():
    paths = get_client_config_paths()
    assert "gemini" in paths
    assert "antigravity" in paths
    assert "vscode" in paths
    assert "chatgpt" not in paths

    assert paths["gemini"][0].parts[-2:] == (".gemini", "settings.json")
    assert paths["antigravity"][0].parts[-3:] == (".gemini", "antigravity", "mcp_config.json")
    assert any(p.parts[-3:] == ("Code", "User", "mcp.json") for p in paths["vscode"])
    assert any(p.parts[-2:] == (".vscode", "mcp.json") for p in paths["vscode"])


def test_gemini_and_antigravity_snippet_and_merge(tmp_path: Path):
    for client in ("gemini", "antigravity"):
        snippet = generate_snippet_for_client(client, mode="local")
        assert "command" in snippet
        assert "args" in snippet
        assert "env" in snippet

        target_file = tmp_path / f"{client}.json"
        target_file.write_text(
            json.dumps({"theme": "dark", "mcpServers": {"other": {"command": "node", "args": ["a.js"]}}}),
            encoding="utf-8",
        )
        ok, msg = merge_config_into_file(target_file, client, mode="uvx")
        assert ok is True, msg
        assert target_file.with_suffix(".json.bak").exists()

        merged = json.loads(target_file.read_text(encoding="utf-8"))
        assert merged["theme"] == "dark"
        assert "other" in merged["mcpServers"]
        assert merged["mcpServers"]["sci-verifier"]["command"] == "uvx"


def test_vscode_snippet_and_merge(tmp_path: Path):
    snippet = generate_snippet_for_client("vscode", mode="local")
    assert snippet["type"] == "stdio"
    assert "command" in snippet
    assert "args" in snippet
    assert "env" in snippet

    target_file = tmp_path / "mcp.json"
    initial = {
        "inputs": [{"id": "apiKey", "type": "promptString"}],
        "servers": {"existing": {"type": "stdio", "command": "npx", "args": ["-y", "demo"]}},
    }
    target_file.write_text(json.dumps(initial), encoding="utf-8")

    ok, msg = merge_config_into_file(target_file, "vscode", mode="local")
    assert ok is True, msg
    assert target_file.with_suffix(".json.bak").exists()

    merged = json.loads(target_file.read_text(encoding="utf-8"))
    assert merged["inputs"] == initial["inputs"]
    assert "existing" in merged["servers"]
    assert "sci-verifier" in merged["servers"]
    assert merged["servers"]["sci-verifier"]["type"] == "stdio"


def test_chatgpt_snippet_cli_print_and_non_write(tmp_path: Path, capsys):
    snippet = generate_snippet_for_client("chatgpt", mode="local")
    assert snippet["transport"] == "streamable-http"
    assert "command" in snippet
    assert "streamable-http" in snippet["args"]
    assert snippet["endpoint_path"] == "/mcp"
    assert snippet["tunnel_command"] == "cloudflared tunnel --url http://127.0.0.1:8000"
    assert any("Developer Mode" in step for step in snippet["instructions"])

    target_file = tmp_path / "chatgpt.json"
    ok, msg = merge_config_into_file(target_file, "chatgpt")
    assert ok is False
    assert "Streamable HTTP" in msg
    assert not target_file.exists()

    rc = run_installer_cli(["--target", "chatgpt", "--print"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert "chatgpt" in out
    assert out["chatgpt"]["endpoint_path"] == "/mcp"
    assert out["chatgpt"]["tunnel_command"] == "cloudflared tunnel --url http://127.0.0.1:8000"
    assert "streamable-http" in out["chatgpt"]["args"]

    rc_no_print = run_installer_cli(["--target", "chatgpt"])
    assert rc_no_print == 0
    out_no_print = json.loads(capsys.readouterr().out)
    assert "chatgpt" in out_no_print
