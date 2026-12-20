"""End-to-end smoke test of podcleaner-editor: the real CLI on generated episodes.

Generates three 30 s episodes of tone bursts (separate tracks with a film, separate tracks
without a film, both voices on one stereo file without a film), runs `pedit run --dry-run` then
a full run on each with Claude turned off and DeepFilterNet skipped (it removes a steady tone as
noise), and checks what a user would get. With a real recording (default: samples/pedit when it
exists), also runs it with its film: two dry runs (the second must read the words cache), then a
full run with DeepFilterNet.

Usage: uv run python .claude/skills/test-rapide/scripts/smoke_test.py
           [--recording DIR] [--no-recording] [--folder-name NAME]
Prints one PASS / FAIL line per check; exit code 1 if any check failed.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import soundfile as sf

from podcleaner_editor.sound.loudness import measure

ROOT = Path(__file__).resolve().parents[4]
RATE = 48000
SECONDS = 30.0
SPEAKERS = ("Julien", "Franck")
_NOISE = np.random.default_rng(0)
_NO_DENOISE = "\n[sound]\ndenoise = false\n"


@dataclass
class Results:
    failed: int = 0
    lines: list[str] = field(default_factory=list)

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        line = f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else "")
        print(line, flush=True)
        self.failed += not ok
        return ok


def _tone(spans: list[tuple[float, float]], freq: float, amp: float = 0.3) -> np.ndarray:
    """A tone burst in each span (seconds) over a faint noise floor (-66 dBFS).

    Like a real microphone: without a background level, nothing counts as loud and, with no
    speech for the VAD to hear in a tone, the whole track would count as one long silence.
    """
    t = np.arange(int(SECONDS * RATE)) / RATE
    on = np.zeros(len(t), dtype=bool)
    for start, end in spans:
        on |= (t >= start) & (t < end)
    noise = _NOISE.normal(0.0, 0.0005, len(t))
    return np.where(on, amp * np.sin(2 * np.pi * freq * t), 0.0) + noise


# Every track is quiet from 12 s to 15 s: one long silence to shorten.
VOICE_A = [(1.0, 6.0), (15.0, 20.0)]
VOICE_B = [(7.0, 12.0), (22.0, 28.0)]
FILM = [(23.0, 28.0)]


def _write(path: Path, data: np.ndarray) -> Path:
    sf.write(path, data, RATE, subtype="PCM_24")
    return path


def make_episodes(folder: Path) -> dict[str, tuple[list[Path], Path | None]]:
    """name → (voice files, film file or None)."""
    folder.mkdir(parents=True, exist_ok=True)
    a, b = _tone(VOICE_A, 440), _tone(VOICE_B, 660)
    julien = _write(folder / "julien.wav", a)
    franck = _write(folder / "franck.wav", b)
    film = _write(folder / "film.wav", _tone(FILM, 880))
    voices = _write(folder / "voices.wav", np.stack([a, b], axis=1))
    return {
        "separate-film": ([julien, franck], film),
        "separate-no-film": ([julien, franck], None),
        "mixed-no-film": ([voices], None),
    }


def write_config(path: Path, extra: str = "") -> Path:
    names = ", ".join(f'"{s}"' for s in SPEAKERS)
    path.write_text(
        f"[recording]\nspeakers = [{names}]\n\n[claude]\nenabled = false\n{extra}", encoding="utf-8"
    )
    return path


def pedit(args: list[str], config: Path) -> subprocess.CompletedProcess:
    cmd = [
        "uv",
        "run",
        "--quiet",
        "--project",
        str(ROOT),
        "pedit",
        "run",
        *args,
        "--config",
        str(config),
    ]
    env = {**os.environ, "PODCLEANER_EDITOR_NO_BANNER": "1"}
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)


def _written(stdout: str) -> list[Path]:
    return [
        Path(line[len("Written: ") :])
        for line in stdout.splitlines()
        if line.startswith("Written: ")
    ]


def _section(text: str, title: str) -> str:
    return text.split(f"### {title}\n\n", 1)[-1].split("\n\n", 1)[0]


def run_episode(
    r: Results, name: str, voices: list[Path], film: Path | None, out: Path, config: Path
) -> None:
    args = [a for v in voices for a in ("--voice", str(v))]
    if film is not None:
        args += ["--film", str(film)]
    args += ["--out", str(out / name)]
    edit = out / name / f"{name}.edit.md"

    dry = pedit([*args, "--dry-run"], config)
    if not r.check(f"{name}: dry run exits 0", dry.returncode == 0, dry.stderr.strip()[-200:]):
        return
    text = edit.read_text(encoding="utf-8") if edit.is_file() else ""
    r.check(
        f"{name}: edit file has Timecodes and Report",
        "## Timecodes" in text and "## Report" in text,
    )
    shortened = re.match(r"(\d+) silences? shortened", _section(text, "Silences"))
    r.check(f"{name}: the 3 s silence is shortened", bool(shortened) and int(shortened[1]) >= 1)
    r.check(
        f"{name}: film track reported as expected",
        ("Film track: none" in text) == (film is None),
    )

    full = pedit(args, config)
    if not r.check(f"{name}: full run exits 0", full.returncode == 0, full.stderr.strip()[-200:]):
        return
    written = _written(full.stdout)
    wavs = [p for p in written if p.suffix == ".wav"]
    expected = len(voices) + (film is not None) + 1  # voice tracks, film, mix
    r.check(
        f"{name}: {expected} WAV files written",
        len(wavs) == expected and all(p.is_file() for p in wavs),
    )
    r.check(
        f"{name}: film.wav only with a film",
        any(p.name.endswith(".film.wav") for p in wavs) == (film is not None),
    )
    frames = {sf.info(p).frames for p in wavs if p.is_file()}
    r.check(f"{name}: every WAV has the same length", len(frames) == 1, f"{sorted(frames)}")
    mix = next((p for p in wavs if p.name.endswith(".mix.wav")), None)
    if r.check(f"{name}: mix written", mix is not None):
        level = measure([mix])
        r.check(
            f"{name}: mix at -16 ± 1 LUFS, ≤ -1 dBTP",
            abs(level.lufs + 16.0) <= 1.0 and level.true_peak_db <= -0.95,
            f"{level.lufs:.1f} LUFS, {level.true_peak_db:.1f} dBTP",
        )
    midi = next((p for p in written if p.suffix == ".mid"), None)
    r.check(
        f"{name}: markers MIDI file readable",
        midi is not None and midi.is_file() and midi.read_bytes()[:4] == b"MThd",
    )


def run_recording(r: Results, recording: Path, out: Path, config: Path) -> None:
    """Two dry runs (the second reads the words cache), then a full run with DeepFilterNet."""
    wavs = sorted(recording.glob("*.wav"))
    film = next((p for p in wavs if "film" in p.stem.lower()), None)
    voices = [p for p in wavs if p is not film and "piste" in p.stem.lower()][:2]
    if len(voices) != 2 or film is None:
        r.check(f"recording {recording.name}: two voice tracks and a film found", False)
        return
    args = ["--voice", str(voices[0]), "--voice", str(voices[1]), "--film", str(film)]
    args += ["--out", str(out / "recording")]
    edit = out / "recording" / "recording.edit.md"
    for attempt in ("first", "second"):
        done = pedit([*args, "--dry-run"], config)
        detail = done.stderr.strip()[-200:]
        if not r.check(f"recording: {attempt} dry run exits 0", done.returncode == 0, detail):
            return
    text = edit.read_text(encoding="utf-8")
    r.check(
        "recording: second dry run reads the words cache", "2 of 2 tracks from the cache" in text
    )
    r.check("recording: one film clip found", "| Film clip |" in text)
    full = pedit(args, config)
    if not r.check("recording: full run exits 0", full.returncode == 0, full.stderr.strip()[-200:]):
        return
    mix = next((p for p in _written(full.stdout) if p.name.endswith(".mix.wav")), None)
    if r.check("recording: mix written", mix is not None and mix.is_file()):
        level = measure([mix])
        r.check(
            "recording: mix at -16 ± 1 LUFS, ≤ -1 dBTP (DeepFilterNet)",
            abs(level.lufs + 16.0) <= 1.0 and level.true_peak_db <= -0.95,
            f"{level.lufs:.1f} LUFS, {level.true_peak_db:.1f} dBTP",
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--recording", type=Path, default=ROOT / "samples" / "pedit")
    parser.add_argument("--no-recording", action="store_true")
    parser.add_argument("--folder-name", default="smoke test")
    args = parser.parse_args(argv)

    r = Results()
    base = Path(tempfile.mkdtemp(prefix="pedit-smoke-"))
    try:
        work = base / args.folder_name
        config = write_config(base / f"{args.folder_name} config.toml")
        # DeepFilterNet removes a steady tone as noise: the generated tracks skip it.
        tones = write_config(base / f"{args.folder_name} tones.toml", _NO_DENOISE)
        for name, (voices, film) in make_episodes(work / "raw").items():
            run_episode(r, name, voices, film, work / "out", tones)
        if not args.no_recording and args.recording.is_dir():
            run_recording(r, args.recording, work / "out", config)
        elif not args.no_recording:
            print(f"SKIP  real recording: {args.recording} not found")
    finally:
        shutil.rmtree(base, ignore_errors=True)
    print(f"\n{'All checks passed.' if not r.failed else f'{r.failed} check(s) failed.'}")
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
