---
name: test-rapide
description: End-to-end smoke test of podcleaner-editor - runs the real `pedit run` (dry run, then full run) on generated episodes in every layout (separate tracks with and without a film, mixed voices without a film) and on samples/pedit when present, checking the edit file, the written WAVs and their lengths, the mix loudness (-16 LUFS, -1 dBTP), the markers file and the words cache. Use it whenever the user asks to check that the tool still works end to end, wants a quick test, a smoke test, "test rapide", or before opening a pull request that touches the pipeline, rendering, studio sound, markers or the CLI, even if they only say "check it still works".
---

# Quick end-to-end test

The fast tests (`uv run pytest`) check each module apart, with a fake denoiser and fake speech detection. This test runs the real command line, the way a user would, and checks the result with numbers: it catches what only shows when the pieces are put together (a missing track, tracks of different lengths, a mix off its loudness, a cache that is not read).

## Run it

From the repository root:

```bash
uv run python .claude/skills/test-rapide/scripts/smoke_test.py
```

Options: `--no-recording` skips the real recording (about 2 minutes faster); `--recording DIR` uses another folder holding `…piste…` voice tracks and a `…film…` track; `--folder-name NAME` names the temporary folder (the compat-windows skill uses `"Été à l'écran"`).

The first full run downloads the DeepFilterNet model and, for the real recording, Whisper (about 1.6 GB) if they are not there yet. Claude is turned off: no subscription use.

## What it does, to explain a failure

1. Generates three 30 s episodes at 48 kHz, tone bursts over a faint noise floor: Julien at 440 Hz (1–6 s, 15–20 s), Franck at 660 Hz (7–12 s, 22–28 s), the film at 880 Hz (23–28 s). Every track is quiet from 12 s to 15 s. Episodes: `separate-film`, `separate-no-film`, `mixed-no-film` (both voices on one stereo file). DeepFilterNet is turned off for them (`[sound] denoise = false`): it removes a steady tone as noise.
2. For each: `pedit run --dry-run`, then a full run, and checks:
   - both runs exit 0;
   - the edit file has its `## Timecodes` and `## Report` sections, says "Film track: none" exactly when there is no film, and shortened the 12–15 s silence;
   - one WAV per voice track, the film WAV only with a film, and the mix; all of the same length;
   - the mix at -16 ± 1 LUFS with a true peak at or below -1 dBTP;
   - the markers MIDI file starts with `MThd`.
3. With `samples/pedit` (or `--recording`): two dry runs, the second must say "2 of 2 tracks from the cache" and the edit file must list a film clip; then a full run with DeepFilterNet, whose mix must reach -16 ± 1 LUFS, ≤ -1 dBTP.
4. One `PASS` / `FAIL` line per check, the run's error output after a failed run, exit code 1 if any check failed. Everything is written in a temporary folder deleted at the end.

A `FAIL` on the loudness with a true peak at -1.0 dBTP means the limiter held the level: look at the `### Sound` section of the edit file (rerun the failing `pedit run` by hand in a folder of your own to keep it).
