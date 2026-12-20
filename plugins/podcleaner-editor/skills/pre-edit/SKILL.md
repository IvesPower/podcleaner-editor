---
name: pre-edit
description: Pre-edit a recorded podcast episode with the podcleaner-editor CLI (pedit) - find the raw WAV files, confirm the command, run it, then sum up the files and markers waiting in Logic Pro. Use it whenever the user asks to pre-edit, edit, clean up or process an episode or a recording ("pre-edit yesterday's episode", "pré-monte l'épisode", "monte le dernier enregistrement"), even if they do not name the tool.
---

# Pre-edit an episode

podcleaner-editor (`pedit`) does the repetitive part of editing a podcast episode: studio sound, long silences, hesitations, overlaps, spoken markers, film clips, Claude's cut suggestions, and markers for Logic Pro. This skill only drives the CLI: it never decides anything about the audio itself, never changes the configuration, and never moves, renames or deletes the user's files. The person finishes the edit in Logic Pro.

## 1. Find the CLI

- In a checkout of this repository (a `pyproject.toml` with `name = "podcleaner-editor"` in the working folder or above): use `uv run pedit`.
- Else: `pedit` on the `PATH` (`pedit version` answers).
- Else: stop and give the install command; Python 3.11 and ffmpeg are needed:

  ```bash
  uv tool install git+https://github.com/IvesPower/podcleaner-editor
  ```

Below, `pedit` means whichever command you found.

## 2. Read the settings

Run `pedit config`. The lines that matter here:

- `paths.episodes_dir`: where the raw recordings are exported;
- `paths.output_dir`: where each episode gets its own folder;
- `recording.speakers`: the two voice names (`Voice A, Voice B` means `pedit init` was never run: suggest it, but carry on if the user prefers).

## 3. Find the episode's files

- Files or a folder the user named: use those.
- Else the newest WAV files in `paths.episodes_dir`. If it is `(not set)` and the user named nothing, ask where the recording is. If the folder does not exist, say so and ask.
- Only WAV files. Read each file's channel count and duration with `ffprobe -v error -show_entries stream=channels:format=duration -of compact <file>`.

Assign the files:

- **One stereo WAV**: both voices on one file (mixed layout): one `--voice`.
- **Two WAVs named after the speakers**: one `--voice` each, in the order of `recording.speakers`.
- **A WAV with `film` in its name**: `--film`. No such file: no `--film`, the episode has voices only.
- Anything else (two WAVs without recognizable names, several recordings from different days, tracks whose durations differ by more than a second): ask which is which. Never guess.

The episode name: what the user said, else the voice file's name without its extension.

## 4. Confirm before running

A full run on a 2-hour episode takes a long time and writes several gigabytes. Show the exact command and what it means, then wait for a yes:

```text
pedit run --voice "<…>/Episode 43.wav" --name "Episode 43"
  layout: mixed voices (one stereo file) · film: none
  output: <output_dir>/Episode 43/ · full run (edited tracks, mix, markers)
```

- Add `--out "<folder>"` instead of `--name` when `paths.output_dir` is `(not set)`: ask where the files should go.
- Full run by default. `--dry-run` (edit file only, no audio) only when the user asks for a test or an analysis only.
- A change the user asks for at this point (another file, another name): show the new command and ask again.

## 5. Run it

Run the command in the background and wait for it to finish; tell the user it is running and roughly what it does (transcription, Claude's opinions, studio sound). Do not start it a second time while it runs. A rerun on the same files reuses the words and Claude's answers already saved in the episode folder.

## 6. Sum up, briefly

When it finishes, a few lines and nothing more:

- the output folder and the files written (the `Written: …` lines);
- the markers by type, counted from the `Type` column of the `## Timecodes` table in `<name>.edit.md` (`Requested cut`, `Clip to add`, `Film clip`, `Overlap`, `Suggestion`, `Theme song`);
- the `Hesitation` markers: not in that table, their count is the "N flagged" on the first line of the `### Hesitations` section (the "removed" ones are already cut);
- Claude's status, from the first line of the `### Claude's opinions` section;
- every line of the run that starts with `⚠`, as is;
- how to bring it into Logic Pro: drag the `.wav` tracks (not the mix) into the project, all at the start; then import the markers, either **File > Import > MIDI File** with `<name>.markers.mid`, or the markers of the mix WAV.

Do not read the edit file back to the user: it is there for them in Logic Pro.

## When it fails

`pedit` prints `Error: …` and exits with code 2. Quote the message and say what would fix it (a missing file, two tracks of different lengths, not enough disk space, ffmpeg not found). Never edit the configuration or the files to get around it; suggest `pedit init` or the change, and let the user do it.
