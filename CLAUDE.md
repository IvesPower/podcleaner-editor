# podcleaner-editor

[Français](CLAUDE.fr.md) · **English**

A Python CLI that does the repetitive part of editing a podcast episode: studio sound, silences, hesitations, overlaps, spoken markers, film clips, Claude's cut suggestions, and an edit file with the timecodes for Logic Pro. Replaces Auphonic.

- Spec: `docs/spec.fr.md` (original, authoritative) · `docs/spec.md` (English)
- Roadmap: `docs/superpowers/plans/2026-11-05-roadmap.md` (and `.fr.md` in French)
- Latest milestone plan: `docs/superpowers/plans/2026-12-20-m6-skills-release.md` (and `.fr.md` in French), design: `docs/superpowers/specs/2026-12-20-m6-skills-release-design.md`

## Commands

The CLI does `init`, `config`, `run`, `learn` and `version`; `run` without `--dry-run` writes the edited tracks, the mix and the markers (milestone M3) and the voices' studio sound (milestone M4: DeepFilterNet 3, ffmpeg filters, film brought to the voices' level, shared gain and linked limiter); `--dry-run` does no sound processing. `run` asks Claude's opinion, also with `--dry-run` (milestone M5); `learn --raw <raw> --edited <edit>` learns the cuts of a hand-edited episode. `--film` is optional (milestone M6: an episode without a film track). Python 3.11 only.

```bash
# Try it on the test recording (samples/pedit, a local link outside git)
uv run pedit run --voice samples/pedit/pedit-full-piste-1-julien.wav \
  --voice samples/pedit/pedit-full-piste-2-franck.wav \
  --film samples/pedit/pedit-full-piste-3-film.wav --out out/pedit --dry-run
```

```bash
uv sync                    # install
uv run pytest              # fast tests (no model, no network)
uv run pytest -m slow      # tests that load a model (Silero, Whisper)
uv run ruff check          # lint
uv run ruff format         # format
uv run pedit               # the CLI (short alias of podcleaner-editor)
```

The `.claude/hooks/python_checks.py` hook runs Ruff and the fast tests after each change to a `.py` file.

## Skills

- `pre-edit` (`plugins/podcleaner-editor/skills/pre-edit/`, the repository's plugin): pre-edit an episode in plain words; to try it from your checkout, `claude --plugin-dir plugins/podcleaner-editor`.
- `test-rapide` (`.claude/skills/`): the real CLI on generated episodes, in every layout, and on `samples/pedit`; before a PR that touches the pipeline, rendering, sound or the CLI.
- `compat-windows` (`.claude/skills/`): before each release.
- `graphify`: see below.

## Repository rules

- `main` is protected: work on a branch (`feat/…`, `fix/…`, `docs/…`, `chore/…`, `test/…`, `ci/…`, `refactor/…`) and everything lands through a pull request, approved by the owner (CODEOWNERS).
- Commit messages in the Conventional Commits format, **in English then French**:
  - title: `type(scope): English summary / résumé en français` (e.g. `feat(silences): shorten long silences / raccourcir les longs blancs`);
  - optional body: a paragraph in English, a blank line, the same in French.
- PR title: same format as a commit title (`type: English / français`).
- PR description: **everything in English first, then everything in French**, separated by `---`. Each version starts with its `## TL;DR`: 1 to 3 plain sentences that say what the PR changes and why, readable without the code. Follow `.github/pull_request_template.md`.
- Documentation in English (`*.md`) and French (`*.fr.md`): any change to one updates the other in the same PR. `CLAUDE.md` (English, the file Claude Code reads) and `CLAUDE.fr.md` (French) follow the same rule.
- A milestone is built in this order: design (`docs/superpowers/specs/<date>-<topic>-design.md` and `.fr.md`), plan (`docs/superpowers/plans/`, in English and French), tests written before the code, one PR per part of the plan.
- Never a real recording in git: `samples/` is a local link outside the repository (in `.gitignore`), and episode files stay on each person's machine.
- Code and output in English: identifiers, comments, docstrings, messages shown, errors, CLI help, edit file, configuration keys. Only the words of the spoken markers (the trigger « Claude » and the action verbs « couper », « ajouter »…), the hesitation words and the Whisper prompt stay in French: they are speech to recognize.

## Spec decisions

| Topic | Decision |
| --- | --- |
| Platforms | macOS and Windows; paths through `pathlib`, never a hard-coded path; text in `encoding="utf-8"` |
| Without Claude | Everything works without Claude: every call has a fixed-rule fallback |
| Access to Claude | Built-in account only: the logged-in Claude Code CLI (subscription), never an API key nor the `anthropic` SDK. The CLI is launched without tools, without a kept session, without settings or MCP, from a temporary folder, without `ANTHROPIC_API_KEY`; an error stops asking it for the rest of the run (same behaviour as podcleaner-clips) |
| Recording layouts | `separate`: two voice WAVs; `mixed`: one stereo WAV of both voices; in both, a film WAV if there is one (`--film` optional: without a film, no clips, no film gain, no `.film.wav`). With `mixed`, no overlaps, "euh" removed only when no other speech at the same time, one processing chain |
| Raw format | WAV only |
| Episode length | About 2 h 10: analysis on a 16 kHz mono copy, never the full-resolution audio in memory |
| Silences | Any silence > 1 s where every track is quiet is brought down to ~0.4 s, with a fade |
| Overlaps | Timecode only, no volume change |
| Sound | Per voice track: DeepFilterNet 3 in two passes (noise and reverb; `[sound] denoise_passes`, chosen by ear by Julien on 29 Nov 2026: some reverb is left after one) then ffmpeg filters (high-pass, EQ, compressor, `[sound] filters`); the film brought to the voices' level (its own gain), then a shared gain and a linked limiter (one envelope over every track, set 0.5 dB below the ceiling) for a mix at -16 LUFS and -1 dBTP; the edit file says what the limiter did; `### Sound` section with before/after measures; WPE set aside; Python 3.11 only (DeepFilterNet); test bench against a single raw / Auphonic pair for now |
| Outputs | Tracks cut at the same points to the sample with a 30 ms crossfade at each join (`<name>.<voice>.wav`, `<name>.film.wav`), stereo mix `<name>.mix.wav` (sum of the written tracks, in float, before the tracks are clipped to integers), one `.md` edit file (Timecodes + Report), MIDI markers (`<name>.markers.mid`) and in the mix WAV; written under a temporary name then renamed, disk space checked |
| Gate | On each voice track (not the film), like Logic's Strip Silence: -30 dB, 0.5 s, attack 10 ms, release 0.1 s (`[gate]`), decided on the level with the bleed test, computed by `analyze()`; values not yet checked by ear |
| Analyses | Always on the original audio; the cut map moves the timecodes onto the final audio |
| Claude's opinions | During the analysis, one kind of question at a time, in batches: "euh" to keep, overlaps to set aside (separate tracks), spoken instructions the rules missed, then cut suggestions (transcript in ~15 min slices overlapping by ~1 min); a suggestion is a `Suggestion` marker (kind, confidence `sure`/`maybe`, reason), never a cut; `Theme song` marker at the end of the opening sentence; answers kept in `<name>.claude.json`; if Claude stops on the way, the slices received stay and the report says which are missing; `### Claude's opinions` section (status, calls, time, tokens, opinions); sound settings by Claude not done yet (after the M4 listening test) |
| Cut examples | `pedit learn` compares Julien's raw and edit word by word; a removed passage of at least 3 words or 1 s becomes an example, in `platformdirs.user_data_dir("podcleaner-editor")/cut_examples.jsonl` (outside the repository); `run` never shows Claude the examples taken from the raw it is processing (file fingerprint) |
| `--dry-run` | Report and timecodes, no audio written |

## CLI interface

| Topic | Decision |
| --- | --- |
| Package / command | `podcleaner_editor` / `podcleaner-editor` and its alias `pedit` (`init`, `run`, `learn`, `config [--path]`, `version`, `--version`). Install: `uv tool install git+https://github.com/IvesPower/podcleaner-editor` |
| Banner | Name in pixel art (half blocks, #fbf2f1 letters on a #94380c badge, the podcast's colours, like podcleaner-clips) at the start of `init`, `run` and the bare command; never outside a terminal; `--no-banner` or `PODCLEANER_EDITOR_NO_BANNER=1`; one-line title if the terminal is too narrow or cannot show the blocks |
| `init` wizard | Asks the questions (output folder, optional raw recordings folder, recording layout, voice names, Claude) and writes the commented template with the answers; current values offered as defaults, replacement after confirmation, atomic write; outside a terminal or with `--no-input`: commented template without questions |
| Configuration | TOML in `platformdirs.user_config_dir("podcleaner-editor")/config.toml`, overridden by `--config` or `PODCLEANER_EDITOR_CONFIG` |
| Errors | `EditorError`: message `Error: …` on stderr, exit code 2, never a Python traceback |

## Settings checked on the test recording

`samples/pedit` (75 s, Julien and Franck, gated to digital silence between sentences), reviewed with Julien on 22 Nov 2026:

| Setting | Value | Why |
| --- | --- | --- |
| `[overlaps] min_s` | 0.15 s | Franck's three attempts last 0.17 to 0.6 s; the rule flags widely, Claude (M5) sets the backchannels aside |
| `[overlaps] floor_hold_s` | 0.5 s | Julien goes on 0.5 s after the last attempt |
| `[overlaps] merge_gap_s` | 0.5 s | A 0.3 s pause by Julien does not end his turn |
| `[levels] own_speech_gap_s` | 0.2 s | The bleed filter, frame by frame, cuts between syllables |
| Noise floor | digital silence left out | Otherwise a floor at -120 dB and every breath counts as a loud sound |
| Spoken markers (`[markers]`) | an explicit call at the start of a sentence: « dis Claude » (« dis » at the start of a sentence, a hesitation before it does not count) or « Claude » followed by a comma or a pause; then an action verb (`cut_words`, `clip_words`); `min_score` 80, `pause_s` 0.5 s, `max_s` 15 s measured from « dis »; the instruction stays in the audio (`cut_instructions = false`), Julien cuts it himself; MIDI and WAV markers named by their type only (`Requested cut`, `Hesitation`…) | On the test recording, Julien gives spoken instructions (« Dis Claude, on va couper ce passage-là… »), not fixed phrases; rule chosen by Julien on 22 Nov 2026, explicit call decided on 23 Nov 2026 so that a first name (« Claude Chabrol ») does not count; after listening on 28 Nov 2026, cutting the instruction made the passage hard to follow |
| Hesitations (`[hesitations]`) | defaults | The 6 "euh" found are all those Julien hears |

Expected result: 3 overlaps (47.7 s, 50.2 s, 50.8 s), 1 film clip (62.3 – 67.4 s), 3 markers (18.7 s Clip to add, 27.6 s Requested cut, 40.3 s Requested cut, instructions kept in the audio), 3 "euh" cut on Julien (13.2 s, 26.9 s, 39.7 s) and 3 flagged on Franck (48.0 s, 50.9 s, 51.3 s, Julien speaking at the same time, `Hesitation` markers), 5 silences shortened (6.8 s removed); checked by the slow tests in `tests/test_pipeline.py`.

## Watch out for

- **Bleed between microphones**: a voice only counts as active if it is louder than the other by `bleed_margin_db`.
- **Laughs and breaths**: a silence also requires that no track goes above its noise floor + 12 dB.
- **Computing time**: only the active passages are transcribed.
- **Reproducibility**: Claude's opinions are written into the edit file.
- **Tests**: the fast tests use no model, no network and not the real `claude` CLI (Claude turned off by default, a fake runner plays the CLI; ffmpeg is allowed); test audio is generated in `tmp_path`.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
