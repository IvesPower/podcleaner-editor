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


def _skill() -> tuple[dict[str, str], str]:
    text = (ROOT / "skills/pre-edit/SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    head, body = text[4:].split("\n---\n", 1)
    fields = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
    return fields, body


def test_skill_frontmatter():
    fields, _ = _skill()
    assert fields["name"] == "pre-edit"
    description = fields["description"]
    assert len(description) < 1024
    assert "pre-edit" in description and "pré-monte" in description


def test_skill_uses_only_real_options():
    import re

    import typer

    from podcleaner_editor.cli import app

    run = typer.main.get_command(app).commands["run"]
    options = {opt for param in run.params for opt in param.opts if opt.startswith("--")}
    _, body = _skill()
    used = set(re.findall(r"(?<![\w-])--[a-z][a-z-]*", body))
    used -= {"--config", "--version", "--help"}  # global or documented elsewhere
    assert used and used <= options, used - options
