"""Freefall setup uses profile-scoped config and keeps other settings intact."""

from pathlib import Path

from hermes_cli.config_store import ConfigLayer, ConfigStore
from hermes_cli.mcp_security import validate_mcp_server_entry
from hermes_constants import get_hermes_home
from integrations.freefall.configure import configure


def test_configure_is_idempotent_and_preserves_unrelated_profile_state(tmp_path: Path):
    python = tmp_path / "freefall" / ".venv" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    python.touch()
    store = ConfigStore.active()
    store.set_key("model", {"provider": "custom", "default": "keep-my-model"})
    store.set_key("mcp_servers.other", {"command": "other-server", "args": []})
    configure(python, mode="dry-run", display=2)
    configure(python, mode="dry-run", display=2)
    data = store.read(ConfigLayer.RAW)
    assert data["model"]["default"] == "keep-my-model"
    assert data["mcp_servers"]["other"]["command"] == "other-server"
    freefall = data["mcp_servers"]["freefall"]
    assert freefall["command"] == str(python.resolve())
    assert freefall["args"] == ["-m", "freefall", "desktop", "--mode", "dry-run", "--display", "2", "--max-edge", "1280"]
    assert not validate_mcp_server_entry("freefall", freefall)
    assert data["tools"]["tool_search"]["enabled"] == "off"
    assert freefall["tools"]["resources"] is False and freefall["tools"]["prompts"] is False
    assert (get_hermes_home() / "skills" / "freefall-desktop" / "SKILL.md").is_file()
