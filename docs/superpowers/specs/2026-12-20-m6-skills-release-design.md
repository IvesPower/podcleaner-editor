# M6: skills and release, design

[Français](2026-12-20-m6-skills-release-design.fr.md) · **English**

20 Dec 2026 · Julien and Claude · Spec: [`docs/spec.md`](../../spec.md) · Roadmap: [`2026-11-05-roadmap.md`](../plans/2026-11-05-roadmap.md)

## Why

M5 is merged: the tool can pre-edit an episode. M6 turns it into a **1.0.0 that Julien uses for the real Pizza Ananar episodes, and that other podcasters can install**. Sharing happens now, not later (Julien's choice, 20 Dec 2026).

Julien's workflow:

1. Julien and Franck record in Logic Pro.
2. Julien exports the raw audio to an episodes folder (for him: `~/Documents/Pizza ananar/episodes`).
3. In Claude Code, he asks Claude to pre-edit the episode.
4. He opens the result in Logic Pro, checks it with the markers, finishes and signs off the edit.

After the pre-edit, Julien wants nothing more from Claude than where the files are and what awaits him in Logic.

## What the real exports taught us

- So far, episodes are exported as **a single stereo WAV** (*Die Hard 2*, *The Night Before*). Only the test recording `samples/pedit` has one track per person and a film track.
- From now on, the ideal is **one track per microphone**, but **a single stereo WAV** remains possible.
- **The film track may be missing**: until podcleaner-clips is used during recording (probably still early 2027), there will be voices only. Yet `pedit run` requires `--film` today.
- **No more multi-part exports**: the *part 1* / *part 2* split came from Auphonic's 2-hour limit, and Auphonic is no longer used.

## Goals, non-goals, anti-goals

**Goals**

1. `pedit run` works without a film track (voices only, separate or mixed).
2. A **`pre-edit`** skill pre-edits an episode from one sentence ("pre-edit yesterday's episode"), installable by anyone as a Claude Code plugin from this repository.
3. A developer who clones the repository and opens it in Claude Code gets the project's rules, hooks, plugins, MCP servers and skills, with a guide on how to use them.
4. Two development skills: **`test-rapide`** and **`compat-windows`**.
5. README, changelog, release notes and version `1.0.0` up to date; tag `v1.0.0` once Julien's checks are done.

**Non-goals**

- The spec's "report review" and "difficult episode" skills: Julien does not want them; `pre-edit` ends with a short summary and that is all.
- The "Auphonic comparison" skill: Auphonic is no longer used. The slow test that compares against the existing raw / Auphonic pair stays.
- Joining multi-part exports.
- Finding a film line quoted out loud and turning it into a clip with podcleaner-clips: becomes milestone **M7** (two repositories, search across the whole film), designed separately after 1.0.0.
- Sound settings chosen by Claude (deferred from M5): still after Julien's listening test, outside M6.

**Anti-goals** (a failure even if it works)

- A skill that decides in the tool's place: `pre-edit` changes neither the configuration, nor the audio, nor the user's files; it calls `pedit` and reports.
- A tool that no longer works without Claude Code: the CLI stays complete and documented on its own.
- A 1.0.0 released with sound or markers not checked in Logic Pro.
- A repository that breaks for a developer without `graphify` or the plugins: hooks stay non-blocking, the guide says what to install.

## Constraints

- Existing rules: Claude through the built-in account only, macOS and Windows, Python 3.11, code and output in English, docs as `*.md` / `*.fr.md` updated together.
- A skill only runs in Claude Code; the CLI is installed separately (`uv tool install git+https://github.com/IvesPower/podcleaner-editor`).
- A Claude Code plugin is shared through a `.claude-plugin/marketplace.json` file in a git repository; the user adds it with `claude plugin marketplace add IvesPower/podcleaner-editor` then `claude plugin install …` (checked in the Claude Code docs on 20 Dec 2026).
- `enabledPlugins` in `.claude/settings.json` does not install a plugin from GitHub: each developer runs `claude plugin install … --scope project` once. A plugin listed by a local marketplace with a relative path needs no install.
- A processed episode lasts about 2 h 10 and processing takes a long time: the skill must run it without blocking the conversation and without rerunning it for nothing.

## Approaches considered

To share the skill:

1. **A Claude Code plugin in this repository** (chosen by Julien). The CLI installs with `uv tool install`, the skill with the repository's marketplace; updates arrive through Claude Code; if `pedit` is missing, the skill gives the install command.
2. **A `skills/` folder to copy into `~/.claude/skills/`**: the simplest, but no updates, everyone keeps their old copy.
3. **A plugin that runs the CLI without installing it** (`uvx --from git+… pedit`): one step only, but the first run downloads torch in the middle of an edit, and the skill's version may not match the CLI's.

## Design

### 1. Optional film track

- `--film` becomes optional in `pedit run`. `Episode.film` becomes `Track | None`; `tracks` then holds the voices only.
- Without a film: no film clip search (no `Film clip` event), no film gain in the sound, no `<name>.film.wav` file, and the rules that depend on the film (silences "all tracks quiet", "euh" during a film clip) look at the voices only.
- The edit file's report says so ("No film track"). The mix is the sum of the voices alone.
- `pedit init` and the configuration do not change: whether there is a film is read from the command line.

### 2. The plugin and the `pre-edit` skill

**Packaging**

- `.claude-plugin/marketplace.json` at the repository root: a `podcleaner-editor` marketplace listing a `podcleaner-editor` plugin whose source is the repository root (`./`).
- `.claude-plugin/plugin.json`: name, description, version matching `pyproject.toml`.
- `skills/pre-edit/SKILL.md` (and any scripts) at the root, as the spec plans.
- For the repository's developers, `.claude/settings.json` declares the same marketplace as a local source and enables the plugin: they try the skill from their own checkout, without installing.

**What the skill does**

1. Checks that `pedit` is installed. Inside this repository it uses `uv run pedit`, otherwise `pedit` on the `PATH`. If missing, it shows the `uv tool install` command and stops.
2. Finds the episode's files:
   - those the user names, or the folder the user names;
   - otherwise the configuration's **episodes folder** (new optional key `[paths] episodes_dir`, asked by `pedit init`), taking its most recent WAVs.
   - It assigns files by name (the configured voice names, "film") and channel count. A single stereo WAV means the `mixed` layout.
3. **Shows what it is about to run and waits for a yes**: files, layout, voices, film or not, output folder, and whether it is a `--dry-run`. A run takes a long time, so better not pick the wrong file. It asks when the assignment is ambiguous (two WAVs with no recognizable name, several recent episodes).
4. Runs `pedit run` in the background and does not rerun it while it is going. The caches (`words.json`, `claude.json`) avoid redoing everything on a rerun.
5. At the end, **a short summary**, nothing more:
   - the output folder and the files written;
   - the number of markers by type (`Requested cut`, `Suggestion`…);
   - Claude's status (used, not logged in, stopped);
   - the terminal's `⚠` warnings;
   - how to import the markers into Logic Pro.
6. On an `Error: …`, it repeats it as is and says what to fix. It never changes the configuration itself.

### 3. The Claude Code development setup

The repository already has `CLAUDE.md`, `.claude/settings.json` (Ruff and pytest hook, graphify hooks, the Superpowers, feature-dev, python-development and skill-creator plugins with their marketplaces), `.mcp.json` (GitHub, Context7, Hugging Face) and the graphify skill. M6 adds:

- **`CLAUDE.md` in English** (the file Claude Code reads) and **`CLAUDE.fr.md`** in French. The rule "this file is in French only" is replaced by the common `*.md` / `*.fr.md` rule.
- **Rules that only lived in Julien's own configuration** move into `CLAUDE.md`: never put a real recording in git (`samples/` stays out of the repository), what the fast tests may use, how to work milestone by milestone (design, then plan in en + fr, tests first, PR).
- **A "Develop with Claude Code / Développer avec Claude Code" guide** in `CONTRIBUTING.md` / `CONTRIBUTING.fr.md`:
  - the commands to install the plugins (`--scope project`);
  - the MCP servers and their token (GitHub);
  - what the hooks do;
  - the project's skills;
  - what happens without `graphify` or `uv`.
- The `pre-edit` skill enabled in the repository (see 2).

### 4. The development skills

In `.claude/skills/`, following podcleaner-clips (a `SKILL.md` that says when to use it, and a script that prints one `PASS` / `FAIL` line per check and exits with code 1 if any fails):

- **`test-rapide`**
  - Generates in a temporary folder a short episode (voices as tone bursts with quiet gaps, film as a tone: `tests/data/` holds no speech clips), in these layouts: separate tracks with film, separate tracks without film, mixed voices.
  - Runs the real CLI, Claude disabled, with `--dry-run` then a full run.
  - Checks:
    - the expected files exist, with the same duration;
    - the mix is at -16 ± 1 LUFS and ≤ -1 dBTP;
    - the markers MIDI file is readable;
    - the edit file's sections are present;
    - a rerun reads the caches.
  - The spec mentioned a real 10-minute excerpt. A generated episode avoids depending on files outside the repository; a real excerpt remains possible as an argument.
- **`compat-windows`**
  - Searches `src/` for hard-coded paths, `open()` without `encoding="utf-8"`, and ffmpeg calls that assume a Unix shell.
  - Checks that ffmpeg is present.
  - Reminds that the Windows CI must be green. To run before each release.

### 5. Documentation and version

- **README** (en + fr):
  - install in two steps (CLI, then plugin);
  - the `pre-edit` skill;
  - optional `--film`;
  - Logic Pro import according to Julien's test;
  - "What it will do" becomes "What it does".
- **Spec** (en + fr): optional film, skills kept and dropped, development setup.
- **Roadmap** (en + fr): M6 with this plan, M7 added (film lines quoted out loud → podcleaner-clips clips).
- **Changelog**: `[Unreleased]` becomes `[1.0.0] - <date>`; `pyproject.toml` and `plugin.json` move to `1.0.0`; release notes in en + fr for the GitHub release.
- **The `v1.0.0` tag and the GitHub release are done by Julien**, after his two checks (below).

## Decided with Julien

- The tool is shared from 1.0.0 (20 Dec 2026).
- Layouts to cover: one track per microphone or a single stereo WAV, with or without film; never in several parts again.
- A single user skill, `pre-edit`, ending with a short summary: no report review or difficult episode skill.
- Film lines quoted out loud and found by podcleaner-clips: outside M6, milestone M7.
- Sharing through a Claude Code plugin in this repository (approach 1).
- A complete Claude Code development setup in the repository.
- `CLAUDE.md` in English and French.

## My calls (correct as needed)

- Dropping the "Auphonic comparison" skill (Auphonic is no longer used; the slow test stays).
- Optional `--film` is part of M6, since 1.0.0 must serve the early-2027 episodes.
- `CLAUDE.md` in English and `CLAUDE.fr.md` in French rather than the reverse: Claude Code only reads `CLAUDE.md`, and that is the rest of the docs' convention.
- The new optional `[paths] episodes_dir` key, so that "pre-edit the latest episode" works without naming a file.
- The skill asks for confirmation before starting a run, and runs a full pass by default (the edited audio is the point); `--dry-run` only when asked.
- A fast test checks that `plugin.json` and `pyproject.toml` have the same version.
- The plugin's source is the repository root, and the skill lives in `skills/` as the spec plans.
- `test-rapide` on a generated episode rather than a real 10-minute excerpt.

## What only Julien can do, before the tag

1. **Listen to the studio sound** on a real episode (full run): ffmpeg filters, two DeepFilterNet passes, gate settings. A setting to change goes through a fix PR before the tag.
2. **Try the markers in Logic Pro**: the MIDI file and the markers in the mix WAV. The README keeps the method that works; if only one works, we decide whether to keep the other.

## Left to the plan

- The details of the "optional film" refactor (about a hundred references to `film` in code and tests), and the order of the PRs.
- The exact text of the `pre-edit` skill, its description (so it triggers on "pre-edit", "edit the episode", "pré-monte"…) and how it follows a background run.
- The exact format of `marketplace.json` and `plugin.json`, taken from the Claude Code docs when writing them.
- How `test-rapide` generates its episode, and the checks of `compat-windows`.

## Verification

- Fast tests: `pedit run` without `--film`, in both layouts, with `--dry-run` and a full run (no `Film clip`, no `film.wav`, "No film track" in the report); reading `[paths] episodes_dir`.
- The slow tests in `tests/test_pipeline.py` still give the expected result on `samples/pedit` with the film.
- `test-rapide` and `compat-windows` pass.
- The plugin installs from the repository (`claude plugin marketplace add`, `claude plugin install`) in a fresh folder, and `pre-edit` pre-edits `samples/pedit` then a real episode.
- A fresh clone opened in Claude Code offers the plugins, and the hooks run or fail without blocking.
