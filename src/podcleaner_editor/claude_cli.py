"""Claude through the built-in account: the Claude Code CLI, logged in with a subscription.

Never an API key: the CLI runs without ANTHROPIC_API_KEY in its environment, from a
temporary folder (no CLAUDE.md read). M1 only checks that the CLI is there and logged in;
`ClaudeClient` asks the questions of M5, launched as in podcleaner-clips.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from podcleaner_editor.advice.report import Usage
from podcleaner_editor.config import Settings

# Runs a command: (args, stdin text, timeout) → completed process (text output).
Runner = Callable[[list[str], str, float], subprocess.CompletedProcess]


def run_cli(args: list[str], stdin: str, timeout: float) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.pop("ANTHROPIC_API_KEY", None)  # the CLI must use the subscription, not a key
    with tempfile.TemporaryDirectory(prefix="podcleaner-editor-") as cwd:
        return subprocess.run(
            args,
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=cwd,
            env=env,
            check=False,
        )


def find_cli() -> str | None:
    """Path of the Claude Code CLI (`claude`, `claude.exe` or `claude.cmd`), if installed.

    Looks in PATH, then where the Claude Code installers put it: the terminal that runs this
    tool does not always have that folder in its PATH.
    """
    found = shutil.which("claude")
    if found:
        return found
    home = Path.home()
    for folder in (home / ".local" / "bin", home / ".claude" / "local"):
        found = shutil.which("claude", path=str(folder))
        if found:
            return found
    return None


def cli_logged_in(cli: str, runner: Runner = run_cli) -> bool | None:
    """True or False from `claude auth status`; None if it cannot tell."""
    try:
        done = runner([cli, "auth", "status", "--json"], "", 30)
        return bool(json.loads(done.stdout)["loggedIn"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None


_CACHE_VERSION = 1


class _CliError(Exception):
    """The CLI call failed; the message says why."""


class ClaudeClient:
    """Asks Claude Code for structured answers, with a cache; the first error stops it."""

    def __init__(
        self,
        cli: str | None,
        model: str,
        *,
        cache_path: Path | None = None,
        runner: Runner = run_cli,
        timeout_s: float = 300.0,
        status: str = "Used.",
    ) -> None:
        self.cli = cli
        self.model = model
        self.status = status
        self.usage: dict[str, Usage] = {}
        self._cache_path = cache_path
        self._runner = runner
        self._timeout_s = timeout_s
        self._answers = self._load_cache()

    @classmethod
    def from_settings(cls, settings: Settings, cache_path: Path | None) -> "ClaudeClient":
        model = settings.claude_model
        if not settings.claude_enabled:
            return cls(None, model, status="Turned off ([claude] enabled = false).")
        cli = find_cli()
        if cli is None:
            return cls(None, model, status="Claude Code is not installed.")
        if cli_logged_in(cli) is False:
            status = "Claude Code is not logged in (run: claude auth login)."
            return cls(None, model, status=status)
        return cls(cli, model, cache_path=cache_path)

    @property
    def available(self) -> bool:
        return self.cli is not None

    def ask(self, kind: str, system: str, prompt: str, schema: dict) -> dict | None:
        """The structured answer of Claude, or None when it cannot or did not answer."""
        if self.cli is None:
            return None
        key = hashlib.sha256(
            json.dumps([self.model, system, prompt, schema], sort_keys=True).encode("utf-8")
        ).hexdigest()
        cached = self._answers.get(key)
        if isinstance(cached, dict):
            self._count(kind, Usage(cached=1))
            return cached
        started = time.monotonic()
        try:
            answer, usage = self._call(system, prompt, schema)
        except _CliError as error:
            text = " ".join(str(error).split()).rstrip(".")
            if "401" in text or "authenticat" in text.lower():
                text += " (run: claude auth login)"
            self.status = f"Stopped after an error: {text}."
            self.cli = None
            return None
        if not usage.seconds:
            usage = usage + Usage(seconds=time.monotonic() - started)
        self._count(kind, usage)
        self._answers[key] = answer
        self._save_cache()
        return answer

    def _count(self, kind: str, usage: Usage) -> None:
        self.usage[kind] = self.usage.get(kind, Usage()) + usage

    def _call(self, system: str, prompt: str, schema: dict) -> tuple[dict, Usage]:
        # The system text goes through a file: claude.cmd on Windows runs through cmd.exe,
        # which cuts an argument at a newline and reads `<` as a redirect.
        with tempfile.TemporaryDirectory(prefix="podcleaner-editor-") as folder:
            system_file = Path(folder) / "system.txt"
            system_file.write_text(system, encoding="utf-8")
            return self._run(self._args(system_file, schema), prompt)

    def _args(self, system_file: Path, schema: dict) -> list[str]:
        return [
            self.cli or "",
            "-p",
            "--output-format",
            "json",
            "--model",
            self.model,
            "--system-prompt-file",
            str(system_file),
            "--json-schema",
            json.dumps(schema),
            "--tools",
            "",
            "--no-session-persistence",
            "--setting-sources",
            "",
            "--strict-mcp-config",
        ]

    def _run(self, args: list[str], prompt: str) -> tuple[dict, Usage]:
        try:
            done = self._runner(args, prompt, self._timeout_s)
        except subprocess.TimeoutExpired as error:
            raise _CliError(f"the CLI timed out after {self._timeout_s:g} s") from error
        except (OSError, subprocess.SubprocessError) as error:
            raise _CliError(f"the CLI could not run ({error})") from error
        try:
            data = json.loads(done.stdout)
        except (TypeError, ValueError) as error:
            detail = " ".join((done.stderr or "").split())[:200]
            raise _CliError(f"unreadable CLI output {detail}".strip()) from error
        if not isinstance(data, dict):
            raise _CliError("unreadable CLI output")
        if data.get("is_error"):
            reported = " ".join(str(data.get("result", "")).split())[:200]
            raise _CliError(f"the CLI reported: {reported}")
        answer = data.get("structured_output")
        if answer is None:
            try:
                answer = json.loads(data.get("result"))
            except (TypeError, ValueError) as error:
                raise _CliError("the CLI gave no structured answer") from error
        if not isinstance(answer, dict):
            raise _CliError("the answer is not an object")
        return answer, _usage_of(data)

    def _load_cache(self) -> dict[str, dict]:
        if self._cache_path is None:
            return {}
        try:
            data = json.loads(self._cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict) or data.get("version") != _CACHE_VERSION:
            return {}
        answers = data.get("answers")
        return answers if isinstance(answers, dict) else {}

    def _save_cache(self) -> None:
        if self._cache_path is None:
            return
        path = self._cache_path
        part = path.with_name(f".{path.name}.part")
        data = {"version": _CACHE_VERSION, "answers": self._answers}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            part.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(part, path)
        except OSError:
            part.unlink(missing_ok=True)  # a cache that cannot be written is only slower


def _usage_of(data: dict) -> Usage:
    raw = data.get("usage")
    raw = raw if isinstance(raw, dict) else {}

    def number(name: str) -> int:
        value = raw.get(name)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    duration = data.get("duration_ms")
    seconds = duration / 1000 if isinstance(duration, (int, float)) else 0.0
    return Usage(
        calls=1,
        seconds=seconds,
        input_tokens=number("input_tokens")
        + number("cache_read_input_tokens")
        + number("cache_creation_input_tokens"),
        output_tokens=number("output_tokens"),
    )
