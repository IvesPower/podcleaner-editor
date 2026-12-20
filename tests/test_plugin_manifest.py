"""The repository is its own Claude Code marketplace, holding one plugin at its root."""

import json
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _json(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def test_marketplace_lists_the_plugin():
    marketplace = _json(".claude-plugin/marketplace.json")
    assert marketplace["name"] == "podcleaner-editor"
    assert marketplace["owner"]["name"]
    assert [(p["name"], p["source"]) for p in marketplace["plugins"]] == [
        ("podcleaner-editor", "./")
    ]


def test_plugin_manifest_at_the_root():
    plugin = _json(".claude-plugin/plugin.json")
    assert plugin["name"] == "podcleaner-editor"
    assert plugin["description"]


def test_plugin_version_matches_package():
    plugin = _json(".claude-plugin/plugin.json")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert plugin["version"] == project["project"]["version"]
