import sys
from pathlib import Path
from typing import Annotated

import typer

from podcleaner_editor import __version__, banner, config, pipeline, prog_name
from podcleaner_editor.advice import examples
from podcleaner_editor.audio_io import require_ffmpeg
from podcleaner_editor.episode import load_episode
from podcleaner_editor.errors import EditorError

app = typer.Typer(
    help="Do the repetitive part of editing a podcast episode.",
    invoke_without_command=True,
    pretty_exceptions_enable=False,
)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def _root(
    ctx: typer.Context,
    _version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_print_version, is_eager=True, help="Show the version and exit."
        ),
    ] = False,
    no_banner: Annotated[
        bool,
        typer.Option(
            "--no-banner", help=f"No title at the start (or set {banner.NO_BANNER_ENV_VAR}=1)."
        ),
    ] = False,
) -> None:
    """Do the repetitive part of editing a podcast episode."""
    if ctx.invoked_subcommand is None:  # the command alone: its help, not an error
        banner.show(ctx)
        typer.echo(ctx.get_help())


def _stdin_is_tty() -> bool:
    return sys.stdin.isatty()


ConfigOption = Annotated[
    Path | None,
    typer.Option(
        "--config",
        help=f"Configuration file (else {config.CONFIG_ENV_VAR}, then the usual location).",
    ),
]


def _output_dir(out: Path | None, name: str | None, settings: config.Settings) -> tuple[Path, str]:
    """Where the episode's files go, and the episode's name."""
    if out is not None:
        return out, name or out.name
    if not name:
        raise EditorError("Give the episode a --name, or choose the folder with --out.")
    if settings.output_dir is None:
        raise EditorError(f"No output folder: pass --out, or set one with `{prog_name()} init`.")
    return settings.output_dir / name, name


@app.command("init")
def init_command(
    ctx: typer.Context,
    config_path: ConfigOption = None,
    no_input: Annotated[
        bool,
        typer.Option("--no-input", help="Ask nothing: write the commented file to fill in."),
    ] = False,
) -> None:
    """Create your configuration file by answering a few questions."""
    banner.show(ctx)
    path = config.resolve_config_path(config_path)
    if not no_input and _stdin_is_tty():
        from podcleaner_editor.wizard import run_wizard

        run_wizard(path)
        return
    config.write_template(path)
    typer.echo(f"Configuration file created: {path}")
    typer.echo("Open it to set output_dir, the recording layout and the speakers' names.")


@app.command("config")
def config_command(
    config_path: ConfigOption = None,
    path_only: Annotated[
        bool, typer.Option("--path", help="Only print where the configuration file is.")
    ] = False,
) -> None:
    """Show the configuration as read, defaults included."""
    path = config.resolve_config_path(config_path)
    if path_only:
        typer.echo(path)
        return
    typer.echo(f"File: {path}" + ("" if path.is_file() else " (not created yet: defaults)"))
    for key, value in config.describe(config.load_settings(path)):
        typer.echo(f"{key} = {value}")


@app.command("run")
def run_command(
    ctx: typer.Context,
    voices: Annotated[
        list[Path],
        typer.Option(
            "--voice",
            help="Voice track (WAV). Twice: one file per voice. Once: both voices on one file.",
        ),
    ],
    film: Annotated[
        Path | None, typer.Option("--film", help="Film track (WAV), if the episode has one.")
    ] = None,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Folder for this episode's files (else output_dir/<name>)."),
    ] = None,
    name: Annotated[
        str | None, typer.Option("--name", help="Episode name (else the --out folder name).")
    ] = None,
    config_path: ConfigOption = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Write the edit file only, no audio.")
    ] = False,
) -> None:
    """Analyse an episode, then write its edited tracks, mix, markers and edit file."""
    banner.show(ctx)
    settings = config.load_settings(config.resolve_config_path(config_path))
    out_dir, episode_name = _output_dir(out, name, settings)
    require_ffmpeg()
    ep = load_episode(voices, film, episode_name, settings)
    if ep.layout != settings.layout:
        typer.echo(
            f"⚠ {len(voices)} voice file(s) given: treated as the {ep.layout} layout "
            f"(the configuration says {settings.layout})."
        )
    for path in pipeline.run(ep, settings, out_dir, dry_run=dry_run, progress=typer.echo):
        typer.echo(f"Written: {path}")


@app.command("learn")
def learn_command(
    ctx: typer.Context,
    raw: Annotated[
        list[Path],
        typer.Option("--raw", help="Raw voice recording (WAV). Twice: one file per voice."),
    ],
    edited: Annotated[Path, typer.Option("--edited", help="The episode as Julien edited it.")],
    name: Annotated[
        str | None, typer.Option("--name", help="Episode name (else the edit's file name).")
    ] = None,
    config_path: ConfigOption = None,
) -> None:
    """Learn what gets cut by comparing a raw recording with its hand edit."""
    banner.show(ctx)
    settings = config.load_settings(config.resolve_config_path(config_path))
    require_ffmpeg()
    for path in [*raw, edited]:
        if not path.is_file():
            raise EditorError(f"File not found: {path}")
    episode_name = name or edited.stem
    count = pipeline.learn(raw, edited, episode_name, settings, progress=typer.echo)
    typer.echo(f"Learned {count} cut examples from {episode_name} ({examples.examples_path()}).")


@app.command()
def version() -> None:
    """Show the version."""
    typer.echo(__version__)


def main() -> None:
    # Click standalone mode handles usage errors itself (exit code 2);
    # EditorError is not a Click exception, so it propagates up to here.
    try:
        app(prog_name=prog_name())
    except EditorError as exc:
        typer.echo(f"Error: {exc}", err=True)
        sys.exit(2)
