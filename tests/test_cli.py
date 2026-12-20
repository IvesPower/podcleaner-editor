import subprocess
import sys

from typer.testing import CliRunner

from podcleaner_editor import pipeline
from podcleaner_editor.cli import app


def _run_main(*body: str) -> subprocess.CompletedProcess:
    """Runs the real main() entry point in a subprocess, after the given setup lines."""
    script = "\n".join(["from podcleaner_editor.cli import app, main", *body, "main()", ""])
    return subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, encoding="utf-8"
    )


def test_version_command_prints_version():
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert "0.1.0" in result.output


def test_version_option():
    result = CliRunner().invoke(app, ["--version"])
    assert result.exit_code == 0
    assert result.output.strip() == "0.1.0"


def test_command_alone_prints_help():
    result = CliRunner().invoke(app, [])
    assert result.exit_code == 0
    assert "version" in result.output


def test_editor_error_exits_2_with_message():
    proc = _run_main(
        "from podcleaner_editor.errors import EditorError",
        "@app.command('boom')",
        "def boom():",
        "    raise EditorError('File not found: x.wav')",
        "import sys; sys.argv = ['pedit', 'boom']",
    )
    assert proc.returncode == 2
    assert "Error: File not found: x.wav" in proc.stderr
    assert "Traceback" not in proc.stdout + proc.stderr


def test_unknown_command_is_a_usage_error_without_traceback():
    proc = _run_main("import sys; sys.argv = ['pedit', 'nope']")
    assert proc.returncode == 2
    assert "nope" in proc.stderr
    assert "Traceback" not in proc.stdout + proc.stderr


def test_cli_run_without_dry_run(make_wav, tmp_path, monkeypatch):
    a = make_wav(tmp_path / "a.wav", seconds=5, sr=8000, signal="tone")
    b = make_wav(tmp_path / "b.wav", seconds=5, sr=8000, signal="tone")
    film = make_wav(tmp_path / "film.wav", seconds=5, sr=8000)
    monkeypatch.setattr(pipeline, "speech_intervals", lambda samples, settings: [])
    out = tmp_path / "ep"
    args = ["run", "--voice", a, "--voice", b, "--film", film, "--out", out]
    result = CliRunner().invoke(app, [str(arg) for arg in args])
    assert result.exit_code == 0, result.output
    assert result.output.count("Written: ") >= 4
    for name in ("ep.edit.md", "ep.mix.wav", "ep.film.wav", "ep.markers.mid"):
        assert f"Written: {out / name}" in result.output
    assert "Writing the edited tracks…" in result.output


def test_learn_command(tmp_path, monkeypatch):
    import numpy as np

    from podcleaner_editor.advice import examples
    from podcleaner_editor.analysis.words import Word
    from podcleaner_editor.audio_io import ANALYSIS_RATE
    from podcleaner_editor.timeline import Interval

    raw_words = [Word(w, i * 0.3, i * 0.3 + 0.25) for i, w in enumerate("a b c d e f g h".split())]
    edit_words = [Word(w, i * 0.3, i * 0.3 + 0.25) for i, w in enumerate("a b g h".split())]
    by_stem = {"raw": raw_words, "final": edit_words}
    current = {"stem": ""}

    def decode(path):
        current["stem"] = path.stem
        return np.zeros(ANALYSIS_RATE * 10, dtype=np.float32)

    class Fake:
        name = "fake"

        def words(self, audio, offset):
            return by_stem[current["stem"]]

    monkeypatch.setattr(pipeline, "decode_mono_16k", decode)
    monkeypatch.setattr(pipeline, "speech_intervals", lambda s, settings: [Interval(0.0, 10.0)])
    monkeypatch.setattr(pipeline, "make_transcriber", lambda settings: Fake())
    monkeypatch.setattr(pipeline, "user_cache_dir", lambda *a, **k: str(tmp_path / "cache"))
    store = tmp_path / "cut_examples.jsonl"
    monkeypatch.setattr(examples, "examples_path", lambda: store)
    raw, final = tmp_path / "raw.wav", tmp_path / "final.wav"
    raw.write_bytes(b"r" * 50)
    final.write_bytes(b"f" * 50)
    args = ["learn", "--raw", str(raw), "--edited", str(final)]
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, result.output
    assert f"Learned 1 cut examples from final ({store})." in result.output


def test_run_without_film_is_accepted(make_wav, tmp_path, monkeypatch):
    from podcleaner_editor import cli

    v = make_wav(tmp_path / "v.wav", seconds=3, channels=2)
    calls = []
    real_load = cli.load_episode

    def recording_load(voices, film, name, settings):
        calls.append(film)
        return real_load(voices, film, name, settings)

    monkeypatch.setattr(cli, "load_episode", recording_load)
    monkeypatch.setattr(pipeline, "run", lambda *a, **k: [])
    result = CliRunner().invoke(app, ["run", "--voice", str(v), "--out", str(tmp_path / "Ep")])
    assert result.exit_code == 0, result.output
    assert calls == [None]
