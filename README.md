# podcleaner-editor

[Français](README.fr.md) · **English**

A command-line tool that does the repetitive part of editing a podcast episode, from the raw recording to tracks that are ready to finish by hand in Logic Pro. It replaces Auphonic for the sound and prepares the remaining manual work with timecodes.

> **Status: on the way to 1.0.0.** The edit works (milestones 1 to 5: silences, overlaps, film clips, transcription, hesitations, voice markers, the edited tracks, the mix and the markers, the studio sound, then Claude's opinions and cut suggestions); milestone 6 adds voice-only recordings, the `pre-edit` skill for Claude Code and the contributor setup. Before 1.0.0, the studio sound settings are checked by ear and the markers in Logic Pro. See the [roadmap](docs/superpowers/plans/2026-11-05-roadmap.md).

## What it does

- **Studio sound**: noise and reverb reduction (DeepFilterNet 3, two passes), then high-pass, EQ and compressor on each voice, and one shared gain so the mix lands at -16 LUFS and -1 dBTP.
- **Silences**: shortens to about 0.4 s every silence longer than 1 s where all tracks are quiet, with a fade.
- **Hesitations**: removes isolated "uh"s that don't break the sentence, and flags the others; Claude can keep one whose cut would break the sentence.
- **Overlapping speech**: marks with a timecode each time someone tries to talk over the other person without taking the floor; Claude sets backchannels and laughs aside.
- **Voice markers**: finds spoken instructions to Claude, a call at the start of a sentence, "dis Claude" or "Claude" followed by a comma or a pause (so a first name such as "Claude Chabrol" does not count), then an action word, such as "Dis Claude, on va couper ce passage-là" ("Claude, we'll cut this part") or "Claude, ajoute un extrait ici" ("Claude, add a clip here"), and marks it; the instruction stays in the audio for you to cut by hand (`[markers] cut_instructions = true` cuts it). Claude also recognizes instructions that are badly worded or badly transcribed.
- **Film clips**: locates every clip played during the recording, from activity on the film track (when the episode has one).
- **Cut suggestions**: Claude reads the transcript and puts a `Suggestion` marker where something should be fixed or removed (a cut asked in passing, a mistake then its correction, a backchannel, a false start, a spoiler, a digression, a film line said again), with its confidence and the reason; nothing is cut, you listen and decide. A `Theme song` marker goes at the end of the opening sentence.

`--dry-run` writes the report and timecodes without touching the audio.

## Two recording layouts

| Layout | You give | Notes |
| --- | --- | --- |
| Separate tracks | one WAV per voice, plus the film track WAV if there is one | everything above |
| Mixed voices | one stereo WAV holding both voices, plus the film track WAV if there is one | overlaps can't be detected or cut, an "uh" is only removed when nobody else speaks at the same time, one sound chain for both voices |

## Outputs

- The voice tracks, gated like Logic Pro's Strip Silence (digital silence where the person is not speaking), and the film track, all cut at the same points with a crossfade at each join so they stay in sync, and a stereo mix (a plain sum of the tracks), all at one shared gain, the film first brought to the voices' level: -16 LUFS and -1 dBTP for the mix.
- One Markdown edit file per episode: timecodes (on the original and on the final audio) and a report (loudness before and after, what was removed, what was flagged).
- Markers as a MIDI file and inside the mix WAV, for Logic Pro and Cakewalk.

## Install

```bash
brew install ffmpeg            # macOS (Windows: winget install ffmpeg)
uv tool install git+https://github.com/IvesPower/podcleaner-editor
```

`podcleaner-editor` and its short alias `pedit` are the same command. In a terminal, it starts with its pixel-art title (`--no-banner` or `PODCLEANER_EDITOR_NO_BANNER=1` to hide it).

To pre-edit from [Claude Code](https://claude.com/claude-code) in plain words, add the plugin too (optional, the CLI works on its own):

```bash
claude plugin marketplace add IvesPower/podcleaner-editor
claude plugin install podcleaner-editor@podcleaner-editor
```

## Configure

```bash
pedit init            # a few questions, then writes your configuration file
pedit config          # shows the configuration as read, defaults included
pedit config --path   # only where the file is
```

`pedit init` asks for the folder of your edited episodes, the folder where you export the raw recordings (optional, used by the Claude Code skill), how you record (one file per voice, or both voices on one stereo file), the first names of the two voices, and whether to use Claude; it checks that Claude Code is installed and logged in. Your current answers are offered as defaults when you run it again. Every other setting is in the file, commented. `pedit init --no-input` writes the commented file without questions.

## Run

Without `--dry-run`, `run` writes the edited audio too; with `--dry-run` it only writes the edit file. A `--dry-run` after a full run leaves the earlier audio files in place: they may no longer match the new edit file.

```bash
# One file per voice
pedit run --voice julien.wav --voice franck.wav --film film.wav --out "Episode 42"

# Both voices on one stereo file
pedit run --voice voices.wav --film film.wav --out "Episode 42"

# Voices only, no film track
pedit run --voice voices.wav --out "Episode 42"

# Analysis only: the edit file, no audio
pedit run --voice julien.wav --voice franck.wav --film film.wav --out "Episode 42" --dry-run
```

`--film` is optional: without it, no film clips are looked for, there is no film gain and no `.film.wav` file, and the mix is the sum of the voices; the edit file says "Film track: none".

This writes `Episode 42/Episode 42.edit.md`: the voice markers, the film clips and the attempts to talk over the other person, with their timecodes on the original and on the edited audio; then a report: the long silences and the "uh"s that will be removed, the "uh"s only flagged (with their timecodes and the words around them), and what was transcribed. `--name` sets the episode name (by default, the `--out` folder name). With an output folder set by `pedit init`, `--name "Episode 42"` is enough: the files go to `<output folder>/Episode 42/`.

Only the passages where someone speaks are transcribed, with Whisper (mlx-whisper on Apple silicon, faster-whisper elsewhere). The first run downloads the Whisper model, about 1.6 GB, once. The words heard are kept in `Episode 42/Episode 42.words.json`, so running again on the same files does not transcribe again.

It also writes, in the same folder:

- `Episode 42.<voice>.wav`: one gated and cut track per voice (one for both voices if they come mixed), in the format of the raw files;
- `Episode 42.film.wav`: the film track (when there is one), cut at the same points, with no gate;
- `Episode 42.mix.wav`: the stereo mix, with the markers written in it;
- `Episode 42.markers.mid`: the markers alone, in a MIDI file.

Each marker is named by its type only: `Requested cut`, `Clip to add`, `Film clip`, `Overlap`, `Hesitation` for a "euh" that could not be cut, `Suggestion` and `Theme song` (from Claude). The reasons are in the edit file.

A 2 h 10 episode weighs about 2.3 GB per track. The sound stage also needs float copies of every track on top of the outputs (about 11 GB more for a 2 h 10 stereo float episode, so about 22 GB free in all); the program checks the free disk space first, and an error leaves no half-written file.

### Importing into Logic Pro

1. Drag the tracks (`.<voice>.wav` and `.film.wav`) into the project, all at the start: they are the same length and stay in sync.
2. Markers: either **File > Import > MIDI file** with `Episode 42.markers.mid`, or **Import Marker from Audio File** on the mix. Which of the two lands best is still to be confirmed in Logic.

### Studio sound

Each voice track goes through DeepFilterNet 3 twice (noise and short reverb; `[sound] denoise_passes`, 2 by default, chosen by ear), then ffmpeg filters (high-pass, EQ, compressor); the film is not processed, only levelled and limited: its own gain brings it to the voices' loudness, so its clips play at the level of the speech (no gain when the analysis found no film clip). Then a limiter on each track, and one linked across them so the mix stays their sum, let one gain, shared by every track and the mix, bring the mix to -16 LUFS without passing -1 dBTP; when the true peak stops it short of the target, the edit file says so. The first run downloads the DeepFilterNet model once. `--dry-run` does no sound processing.

The `### Sound` section of the edit file gives the chain, the film gain, the shared gain, how much the linked limiter lowered (passages, seconds, deepest reduction), and the loudness and true peak of each file before and after. The `[sound]` section of the configuration sets it: `enabled`, `denoise` (`false` keeps the ffmpeg filters only), `filters` (the ffmpeg filter chain, to tune by ear), `target_lufs` (-16.0) and `true_peak_db` (-1.0).

## Pre-edit from Claude Code

With the plugin installed, ask Claude Code in plain words: "pre-edit the latest episode", "pré-monte l'épisode d'hier". The `pre-edit` skill finds the WAV files (those you name, else the newest in the folder of raw recordings set by `pedit init`), works out the layout and whether there is a film track, shows you the `pedit run` command and waits for your yes. Then it runs it and sums up in a few lines: the files written, the markers by type, Claude's status, any warning, and how to import into Logic Pro. It never changes your configuration or your files.

## Claude, optional

All signal processing runs locally with open source tools (ffmpeg, DeepFilterNet, Silero VAD, Whisper). With [Claude Code](https://claude.com/claude-code) installed and logged in (`claude auth login`), the tool asks Claude through your Claude subscription, never through an API key, to make the judgement calls where a fixed rule fails. Claude reads the timestamped transcript, never the audio, and every opinion it gives is logged in the edit file. Without Claude Code, fixed rules are used.

Claude is asked, in turn, about the "uh"s the rules would cut, the overlaps (separate tracks only), the passages that may be spoken instructions, then for cut suggestions (the transcript in slices of about 15 minutes). The `### Claude's opinions` section of the edit file gives the status (used, not logged in, turned off, stopped after an error), the calls, time and tokens per kind of question, the slices left without an answer if Claude stopped partway, and each opinion with its timecode and reason. The answers are kept in `Episode 42/Episode 42.claude.json`: running again asks Claude nothing. `[claude] enabled = false` turns it off.

### Learning from edited episodes

```bash
pedit learn --raw raw.wav --edited "Episode 41 edited.wav"
pedit learn --raw julien.wav --raw franck.wav --edited "Episode 41 edited.wav"
```

`pedit learn` transcribes a raw recording and your hand edit of it, compares them word by word, and keeps each passage you removed (at least 3 words or 1 s) as an example, with the sentences around it. The examples go to `cut_examples.jsonl` in the user data folder (outside the repository; they hold the episodes' words); learning the same episode again replaces its examples. `run` then shows Claude your most recent examples so its suggestions follow your taste, never the examples taken from the raw it is processing. `learn` asks Claude nothing.

## Requirements

- macOS or Windows
- Python 3.11 (DeepFilterNet does not support 3.12 yet), with [uv](https://docs.astral.sh/uv/)
- [ffmpeg](https://ffmpeg.org/) on the `PATH` (`brew install ffmpeg` on macOS, `winget install ffmpeg` on Windows)
- Input: WAV files only

## Documentation

| Document | English | Français |
| --- | --- | --- |
| Specification | [docs/spec.md](docs/spec.md) | [docs/spec.fr.md](docs/spec.fr.md) (reference) |
| Roadmap | [roadmap](docs/superpowers/plans/2026-11-05-roadmap.md) | [feuille de route](docs/superpowers/plans/2026-11-05-roadmap.fr.md) |
| Milestone 1 plan | [M1 plan](docs/superpowers/plans/2026-11-05-m1-foundations-analysis.md) | [plan M1](docs/superpowers/plans/2026-11-05-m1-foundations-analysis.fr.md) |
| Milestone 2 plan | [M2 plan](docs/superpowers/plans/2026-11-22-m2-transcription-markers.md) | [plan M2](docs/superpowers/plans/2026-11-22-m2-transcription-markers.fr.md) |
| Milestone 4 plan | [M4 plan](docs/superpowers/plans/2026-11-28-m4-studio-sound.md) | [plan M4](docs/superpowers/plans/2026-11-28-m4-studio-sound.fr.md) |
| Milestone 5 plan | [M5 plan](docs/superpowers/plans/2026-12-13-m5-claude-layer.md) | [plan M5](docs/superpowers/plans/2026-12-13-m5-claude-layer.fr.md) |
| Changelog | [CHANGELOG.md](CHANGELOG.md) | [CHANGELOG.fr.md](CHANGELOG.fr.md) |

## Contributing

Pull requests are welcome. `main` is protected and every PR is approved by the maintainer. Commits and PR titles follow Conventional Commits, in English then French. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
