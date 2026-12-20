"""The repository is its own Claude Code marketplace, holding one plugin in its own folder.

The plugin is not the repository root: Claude Code would also load the root's `.mcp.json`,
hooks and agents into every user's session.
"""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "podcleaner-editor"


def _json(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def test_marketplace_lists_the_plugin():
    marketplace = _json(".claude-plugin/marketplace.json")
    assert marketplace["name"] == "podcleaner-editor"
    assert marketplace["owner"]["name"]
    assert [(p["name"], p["source"]) for p in marketplace["plugins"]] == [
        ("podcleaner-editor", "./plugins/podcleaner-editor")
    ]


def test_plugin_holds_only_its_skill():
    assert not (PLUGIN / ".mcp.json").exists()
    assert {p.name for p in PLUGIN.iterdir()} == {".claude-plugin", "skills"}


def test_plugin_manifest():
    plugin = _json("plugins/podcleaner-editor/.claude-plugin/plugin.json")
    assert plugin["name"] == "podcleaner-editor"
    assert plugin["description"]


def test_plugin_version_matches_package():
    plugin = _json("plugins/podcleaner-editor/.claude-plugin/plugin.json")
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert plugin["version"] == project["project"]["version"]


def _skill() -> tuple[dict[str, str], str]:
    text = (PLUGIN / "skills/pre-edit/SKILL.md").read_text(encoding="utf-8")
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


def test_skill_counts_hesitations_where_the_edit_file_lists_them():
    # Flagged hesitations are markers in Logic but not rows of the Timecodes table: their
    # count is on the first line of the edit file's `### Hesitations` section.
    from podcleaner_editor.events import EventType

    _, body = _skill()
    [table_line] = [line for line in body.splitlines() if "`Type` column" in line]
    listed = table_line.split("(", 1)[1]  # the types, after "… in `<name>.edit.md` ("
    in_table = set(re.findall(r"`([A-Z][a-z]+(?: [a-z]+)?)`", listed))
    assert in_table <= {e.value for e in EventType}, in_table
    assert "Hesitation" not in in_table
    assert "### Hesitations" in body
