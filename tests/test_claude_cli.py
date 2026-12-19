import json
import subprocess
from pathlib import Path

import pytest

from podcleaner_editor import claude_cli
from podcleaner_editor.advice.report import Usage
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.config import Settings


def _runner(stdout: str):
    def run(args, stdin, timeout):
        return subprocess.CompletedProcess(args, 0, stdout=stdout, stderr="")

    return run


def test_cli_logged_in_reads_json():
    assert claude_cli.cli_logged_in("claude", _runner('{"loggedIn": true}')) is True
    assert claude_cli.cli_logged_in("claude", _runner('{"loggedIn": false}')) is False
    assert claude_cli.cli_logged_in("claude", _runner("not json")) is None


def test_cli_logged_in_when_the_command_fails():
    def broken(args, stdin, timeout):
        raise OSError("no such file")

    assert claude_cli.cli_logged_in("claude", broken) is None


def test_find_cli_looks_outside_path(monkeypatch, tmp_path):
    folder = tmp_path / ".local" / "bin"
    monkeypatch.setattr(claude_cli.Path, "home", lambda: tmp_path)

    def which(name, path=None):
        return str(folder / name) if path == str(folder) else None

    monkeypatch.setattr(claude_cli.shutil, "which", which)
    assert claude_cli.find_cli() == str(folder / "claude")


def test_find_cli_none(monkeypatch, tmp_path):
    monkeypatch.setattr(claude_cli.Path, "home", lambda: tmp_path)
    monkeypatch.setattr(claude_cli.shutil, "which", lambda name, path=None: None)
    assert claude_cli.find_cli() is None


def test_the_cli_never_gets_the_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    seen = {}

    def fake_run(args, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(args, 0, stdout="{}", stderr="")

    monkeypatch.setattr(claude_cli.subprocess, "run", fake_run)
    claude_cli.run_cli(["claude", "auth", "status"], "", 5)
    assert "ANTHROPIC_API_KEY" not in seen["env"]


# --- ClaudeClient ---


SCHEMA = {"type": "object"}
GOOD = json.dumps(
    {
        "structured_output": {"a": 1},
        "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 3},
        "duration_ms": 1200,
    }
)


class Recorder:
    def __init__(self, stdout: str = GOOD):
        self.stdout = stdout
        self.calls: list[tuple[list[str], str, float]] = []

    def __call__(self, args, stdin, timeout):
        self.calls.append((args, stdin, timeout))
        return subprocess.CompletedProcess(args, 0, stdout=self.stdout, stderr="")


def test_ask_reads_structured_output():
    client = ClaudeClient("claude", "m", runner=Recorder())
    assert client.ask("x", "sys", "prompt", SCHEMA) == {"a": 1}
    assert client.usage["x"] == Usage(calls=1, seconds=1.2, input_tokens=15, output_tokens=3)


def test_ask_falls_back_to_result_json():
    client = ClaudeClient("claude", "m", runner=Recorder(json.dumps({"result": '{"a": 1}'})))
    assert client.ask("x", "sys", "prompt", SCHEMA) == {"a": 1}


def test_ask_passes_the_exact_flags():
    runner = Recorder()
    system = "line one\n<line two> & more"
    seen = []

    def spy(args, stdin, timeout):
        path = Path(args[args.index("--system-prompt-file") + 1])
        seen.append((path, path.read_text(encoding="utf-8")))
        return runner(args, stdin, timeout)

    ClaudeClient("/bin/claude", "m", runner=spy).ask("x", system, "the text", SCHEMA)
    args, stdin, _ = runner.calls[0]
    path, content = seen[0]
    assert content == system
    assert not path.exists()  # the temporary folder is gone after the call
    assert args == [
        "/bin/claude",
        "-p",
        "--output-format",
        "json",
        "--model",
        "m",
        "--system-prompt-file",
        str(path),
        "--json-schema",
        json.dumps(SCHEMA),
        "--tools",
        "",
        "--no-session-persistence",
        "--setting-sources",
        "",
        "--strict-mcp-config",
    ]
    assert stdin == "the text"


def _timeout(args, stdin, timeout):
    raise subprocess.TimeoutExpired(args, timeout)


def _oserror(args, stdin, timeout):
    raise OSError("boom")


@pytest.mark.parametrize(
    ("runner", "cause"),
    [
        (Recorder(json.dumps({"is_error": True, "result": "rate limited"})), "rate limited"),
        (Recorder("not json"), "unreadable"),
        (Recorder(json.dumps({"structured_output": [1]})), "not an object"),
        (_timeout, "timed out"),
        (_oserror, "boom"),
    ],
)
def test_first_error_stops_asking(runner, cause):
    calls = []

    def counting(args, stdin, timeout):
        calls.append(1)
        return runner(args, stdin, timeout)

    client = ClaudeClient("claude", "m", runner=counting)
    assert client.ask("x", "s", "p", SCHEMA) is None
    assert not client.available
    assert client.status.startswith("Stopped after an error")
    assert cause in client.status
    assert client.ask("x", "s", "p2", SCHEMA) is None
    assert len(calls) == 1


def test_error_status_has_one_final_period():
    reported = json.dumps({"is_error": True, "result": "Token expired. Log in again."})
    client = ClaudeClient("claude", "m", runner=_runner(reported))
    assert client.ask("x", "s", "p", SCHEMA) is None
    assert client.status == "Stopped after an error: the CLI reported: Token expired. Log in again."


def test_answers_are_cached(tmp_path):
    cache = tmp_path / "claude.json"
    ClaudeClient("claude", "m", cache_path=cache, runner=Recorder()).ask("x", "s", "p", SCHEMA)
    runner = Recorder()
    second = ClaudeClient("claude", "m", cache_path=cache, runner=runner)
    assert second.ask("x", "s", "p", SCHEMA) == {"a": 1}
    assert runner.calls == []
    assert second.usage["x"] == Usage(cached=1)
    second.ask("x", "s", "other text", SCHEMA)
    ClaudeClient("claude", "other", cache_path=cache, runner=runner).ask("x", "s", "p", SCHEMA)
    assert len(runner.calls) == 2


def test_broken_cache_starts_afresh(tmp_path):
    cache = tmp_path / "claude.json"
    cache.write_text("not json", encoding="utf-8")
    runner = Recorder()
    assert ClaudeClient("claude", "m", cache_path=cache, runner=runner).ask("x", "s", "p", SCHEMA)
    assert json.loads(cache.read_text(encoding="utf-8"))["version"] == 1
    assert ClaudeClient("claude", "m", cache_path=cache, runner=runner).ask("x", "s", "p", SCHEMA)
    assert len(runner.calls) == 1


def test_ask_without_a_cli_does_nothing():
    client = ClaudeClient(None, "m", runner=Recorder())
    assert client.ask("x", "s", "p", SCHEMA) is None
    assert client.usage == {}


def test_working_client_status():
    assert ClaudeClient("claude", "m").status == "Used."


def test_from_settings_status(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("no call expected")

    monkeypatch.setattr(claude_cli, "find_cli", boom)
    off = ClaudeClient.from_settings(Settings(claude_enabled=False), None)
    assert off.status == "Turned off ([claude] enabled = false)."
    assert not off.available

    monkeypatch.setattr(claude_cli, "find_cli", lambda: None)
    assert ClaudeClient.from_settings(Settings(), None).status == "Claude Code is not installed."

    monkeypatch.setattr(claude_cli, "find_cli", lambda: "claude")
    monkeypatch.setattr(claude_cli, "cli_logged_in", lambda cli, runner=None: False)
    out = ClaudeClient.from_settings(Settings(), None)
    assert out.status == "Claude Code is not logged in (run: claude auth login)."
    assert out.ask("x", "s", "p", SCHEMA) is None

    monkeypatch.setattr(claude_cli, "cli_logged_in", lambda cli, runner=None: None)
    assert ClaudeClient.from_settings(Settings(), None).available


def test_error_status_hints_at_login_when_unauthenticated():
    reported = json.dumps({"is_error": True, "result": "API Error: 401 invalid credentials"})
    client = ClaudeClient("claude", "m", runner=_runner(reported))
    assert client.ask("x", "s", "p", SCHEMA) is None
    assert client.status.endswith("(run: claude auth login).")
    other = json.dumps({"is_error": True, "result": "Not Authenticated"})
    client = ClaudeClient("claude", "m", runner=_runner(other))
    client.ask("x", "s", "p", SCHEMA)
    assert client.status.endswith("(run: claude auth login).")


def test_error_status_collapses_whitespace():
    reported = json.dumps({"is_error": True, "result": "rate\n  limited\t\nnow"})
    client = ClaudeClient("claude", "m", runner=_runner(reported))
    client.ask("x", "s", "p", SCHEMA)
    assert client.status == "Stopped after an error: the CLI reported: rate limited now."
