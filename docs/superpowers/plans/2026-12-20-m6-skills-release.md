# M6: skills and release, implementation plan

[Français](2026-12-20-m6-skills-release.fr.md) · **English**

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make podcleaner-editor a 1.0.0 that runs on voice-only recordings, pre-edits an episode from a Claude Code skill installable as a plugin, and ships a complete Claude Code setup for contributors.

**Architecture:** The film track becomes optional end to end (`Episode.film: Track | None`), with each pipeline stage skipping film work when it is `None`. The repository becomes its own Claude Code marketplace holding one plugin (root `./`) with one skill, `skills/pre-edit`, which only drives the `pedit` CLI. Development skills live in `.claude/skills/` with standalone PASS/FAIL scripts.

**Tech Stack:** Python 3.11, Typer, numpy, soundfile, ffmpeg, pytest; Claude Code plugins (`.claude-plugin/marketplace.json`, `plugin.json`, `SKILL.md`).

**Spec:** [`docs/superpowers/specs/2026-12-20-m6-skills-release-design.md`](../specs/2026-12-20-m6-skills-release-design.md)

## Global Constraints

- Python `>=3.11,<3.12`; paths through `pathlib`, text files with `encoding="utf-8"`; must work on macOS and Windows.
- Code, comments, CLI output, errors, skill text: English. Docs: every `*.md` change has its `*.fr.md` twin in the same PR.
- Fast tests: no model, no network, no real `claude` CLI; audio generated in `tmp_path`; ffmpeg allowed.
- Errors: `EditorError`, printed `Error: …` on stderr, exit code 2, never a traceback.
- The skill never edits the configuration, the audio or the user's files; it asks before starting a run; full run by default, `--dry-run` only when asked.
- Branches `feat/…`, `docs/…`, `chore/…`; commits `type(scope): English / français` ending with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`; PRs follow `.github/pull_request_template.md`.
- Expected result of the slow tests on `samples/pedit` (with film) is unchanged.

## Review Focus

1. **Voice-only stereo WAV, the most likely real input in early 2027**: `pedit run --voice ep.wav` (no `--film`) must analyse, render and level without touching film code paths. Test in Task 3: `test_run_without_film_mixed_layout`.
2. **A voice-only run whose silences are judged on the voices alone**: a 2 s gap where both voices are quiet becomes a silence cut. Test in Task 2: `test_silences_without_film`.
3. **Tracks of different lengths without film**: the length check still compares the voices with each other. Test in Task 1: `test_voices_only_length_mismatch`.
4. **`episodes_dir` that no longer exists or is a file**: reading the config gives a clear `EditorError` only on a wrong type, not on a missing folder (the skill reports a missing folder). Test in Task 4: `test_episodes_dir_may_be_missing`.
5. **Plugin version drift**: `plugin.json` and `pyproject.toml` disagree after a version bump. Test in Task 5: `test_plugin_version_matches_package`.

---

## PR 1: `feat/optional-film`, the film track becomes optional

### Task 1: `Episode` and `pedit run` without `--film`

**Files:**
- Modify: `src/podcleaner_editor/episode.py`
- Modify: `src/podcleaner_editor/cli.py:121` (the `--film` option)
- Modify: `src/podcleaner_editor/wizard.py:59-60,124` (layout descriptions and the "Next:" hint)
- Test: `tests/test_episode.py`, `tests/test_cli.py`, `tests/test_wizard.py`

**Interfaces:**
- Produces: `Episode.film: Track | None`; `Episode.has_film -> bool`; `Episode.tracks` = voices, then the film when present; `load_episode(voices: Sequence[Path], film: Path | None, name: str, settings: Settings) -> Episode`.

- [ ] **Step 1: Write the failing tests** in `tests/test_episode.py`:

```python
def test_voices_only_episode(make_wav, tmp_path):
    v = make_wav(tmp_path / "v.wav", seconds=3, channels=2)
    ep = load_episode([v], None, "Ep", SETTINGS)
    assert ep.film is None and not ep.has_film
    assert [t.label for t in ep.tracks] == ["Julien + Franck"]
    assert ep.layout == "mixed"

def test_voices_only_length_mismatch(make_wav, tmp_path):
    a = make_wav(tmp_path / "a.wav", seconds=3)
    b = make_wav(tmp_path / "b.wav", seconds=10)
    with pytest.raises(EditorError, match="same length"):
        load_episode([a, b], None, "Ep", SETTINGS)
```

And in `tests/test_cli.py`, `test_run_without_film_is_accepted`: invoking `run --voice v.wav --out <tmp>/Ep --dry-run` (pipeline monkeypatched to return `[]`) exits 0 and `load_episode` receives `film=None`. Use the existing fixtures' signatures (`make_wav` in `tests/conftest.py`).

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_episode.py tests/test_cli.py -k "film or voices_only" -v`
Expected: FAIL (`load_episode` calls `Path(None)`; Typer reports `--film` missing).

- [ ] **Step 3: Implement**
  - `episode.py`: `film: Track | None = None`; `has_film` property; `tracks` appends the film only when present; `load_episode` builds the film track only when `film is not None`. Update the module docstring ("and the film track, when there is one").
  - `cli.py`: `film: Annotated[Path | None, typer.Option("--film", help="Film track (WAV), if the episode has one.")] = None`.
  - `wizard.py`: layout lines become `"separate: one WAV file per voice (plus the film track, if any)"` and `"mixed:    one stereo WAV with both voices (plus the film track, if any)"`; the hint becomes `f"\nNext: {prog_name()} run {voices} [--film <film.wav>] --name <episode> --dry-run"`. Update the matching assertions in `tests/test_wizard.py`.

- [ ] **Step 4: Run the tests**

Run: `uv run pytest tests/test_episode.py tests/test_cli.py tests/test_wizard.py -v`
Expected: PASS.

- [ ] **Step 5: Commit** `feat(episode): make the film track optional / rendre la piste film facultative`

### Task 2: Analysis without a film track

**Files:**
- Modify: `src/podcleaner_editor/pipeline.py:192-283` (`analyze`)
- Modify: `src/podcleaner_editor/report/markdown.py` (Report section)
- Test: `tests/test_pipeline.py`, `tests/test_markdown.py`

**Interfaces:**
- Consumes: `Episode.film`, `Episode.has_film` (Task 1).
- Produces: `analyze()` works on a film-less episode: no film decode, `clips = []`, no `FILM_CLIP` event, `find_silence_cuts(activities, …)` without the film activity. `render_edit_file` prints the line `- Film track: none (no film clips searched).` in the Report section when `result.episode.film is None`.

- [ ] **Step 1: Write the failing tests** in `tests/test_pipeline.py`, reusing `_voice`, `_fake_vad`, `_analyze`:

```python
def test_analyze_without_film(tmp_path):
    v = _voice(tmp_path / "v.wav", 10, spans=[(1, 4), (7, 9)], channels=2)
    ep = load_episode([v], None, "Ep", SETTINGS)
    result = _analyze(ep, _NoWords(), _fake_vad({10: [I(1, 4), I(7, 9)]}))
    assert not [e for e in result.events if e.type == EventType.FILM_CLIP]

def test_silences_without_film(tmp_path):
    # Two separate voices, both quiet between 4 s and 7 s: one silence cut, judged on voices only.
    ...
    assert [(c.start, c.end) for c in result.silence_cuts.cuts]  # one cut inside (4, 7)
```

Write `test_silences_without_film` with two `_voice` files of 10 s and the same assertion style as `test_analyze_with_fake_vad` (the cut lies inside `(4, 7)` and leaves `settings.silence_target_s`). If `_voice` has no `channels` argument, add one (default 1). In `tests/test_markdown.py`, `test_report_says_no_film_track` checks the exact line above.

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_pipeline.py tests/test_markdown.py -k "without_film or no_film" -v`
Expected: FAIL (`AttributeError: 'NoneType' object has no attribute 'info'`).

- [ ] **Step 3: Implement** in `analyze`: decode the film and compute `film_on`/`clips` only when `episode.has_film`, else `film_on = []`, `clips = []`; pass `[*activities, *([film_on] if episode.has_film else [])]` to `find_silence_cuts`. Add the report line in `report/markdown.py`.

- [ ] **Step 4: Run the fast tests**

Run: `uv run pytest -v`
Expected: PASS (all existing tests unchanged).

- [ ] **Step 5: Commit** `feat(pipeline): analyse an episode without a film track / analyser un épisode sans piste film`

### Task 3: Render and studio sound without a film track

**Files:**
- Modify: `src/podcleaner_editor/pipeline.py:425-560` (`_render`, `_level`, `_render_with_sound`)
- Modify: `src/podcleaner_editor/report/markdown.py:33,154` (`SoundInfo.film_gain_db`, sound line)
- Test: `tests/test_pipeline.py`, `tests/test_markdown.py`

**Interfaces:**
- Consumes: Task 1 and 2.
- Produces: `SoundInfo.film_gain_db: float | None` (`None` = no film); `_level(...) -> tuple[list[Path], Path | None]`; no `<name>.film.wav` written when there is no film. The sound line prints `film —` instead of `film +x.x dB` when `film_gain_db is None`.

- [ ] **Step 1: Write the failing tests** in `tests/test_pipeline.py`, modelled on `test_run_writes_every_output` and `_sound_run`:
  - `test_run_without_film_writes_no_film_track`: separate voices, no film, sound disabled; the written list has the two voice files, `mix.wav` and `markers.mid`, and no `*.film.wav`; the mix length equals a voice file's length.
  - `test_run_without_film_mixed_layout`: one stereo voice file, no film, sound **enabled** with `IdentityDenoiser`; the run succeeds, the mix is at `-16 ± 1` LUFS (`measure([mix]).lufs`) and `≤ -1.0` dBTP, and the edit file's sound line contains `film —`.
  - In `tests/test_markdown.py`, `test_sound_line_without_film`.

- [ ] **Step 2: Run them and see them fail**

Run: `uv run pytest tests/test_pipeline.py tests/test_markdown.py -k "without_film" -v`
Expected: FAIL.

- [ ] **Step 3: Implement**
  - `_render`: append the film `RenderTrack` only when `episode.has_film`.
  - `_level`: return `(voices, None)` without a film; `_render_with_sound`: no film bytes in `extra`, `fg = None`, measure `[*voices]` / `[*limited]` without the film, `film_gain_db=fg`; the written/befores rows follow `episode.tracks` (already film-free).
  - `report/markdown.py`: type `float | None` and the `film —` text.

- [ ] **Step 4: Run all fast tests, then the slow pipeline tests**

Run: `uv run pytest -v` then `uv run pytest -m slow tests/test_pipeline.py -v`
Expected: PASS; the slow tests still find 3 overlaps, 1 film clip, 3 markers, 6 "euh", 5 silences on `samples/pedit` (skipped if the samples are absent).

- [ ] **Step 5: Commit** `feat(sound): render and level an episode without a film track / monter et niveler un épisode sans piste film`

- [ ] **Step 6: Docs and PR.** README (en + fr): `--film` optional in "Run", the voice-only example; CHANGELOG `[Unreleased]` "Added" line (en + fr); spec (en + fr): the two layouts "plus the film track, if any". Run `graphify update .`, open PR 1.

---

## PR 2: `feat/pre-edit-skill`, episodes folder, plugin and skill

### Task 4: `[paths] episodes_dir`

**Files:**
- Modify: `src/podcleaner_editor/config.py` (field, key table near line 99, `_convert`, commented template)
- Modify: `src/podcleaner_editor/wizard.py` (one more question after the output folder)
- Test: `tests/test_config.py`, `tests/test_wizard.py`

**Interfaces:**
- Produces: `Settings.episodes_dir: Path | None = None`, TOML key `[paths] episodes_dir`, description `"Folder where the raw recordings are exported (used by the pre-edit skill)."`; shown by `pedit config`.

- [ ] **Step 1: Write the failing tests**: `test_episodes_dir_is_read` (`~/x` expanded to a `Path`), `test_episodes_dir_must_be_a_path` (`episodes_dir = 3` → `EditorError` naming the key), `test_episodes_dir_may_be_missing` (a folder that does not exist loads fine), and in `test_wizard.py` the question `"Folder where you export the raw recordings (Enter to skip)"` whose empty answer leaves the key commented out.
- [ ] **Step 2: Run** `uv run pytest tests/test_config.py tests/test_wizard.py -k episodes -v`, expect FAIL.
- [ ] **Step 3: Implement** like `output_dir` (`_convert` shares the folder-path branch), but the wizard does not offer to create the folder and accepts an empty answer.
- [ ] **Step 4: Run** `uv run pytest -v`, expect PASS.
- [ ] **Step 5: Commit** `feat(config): add the episodes folder / ajouter le dossier des épisodes`

### Task 5: The repository as a plugin marketplace

**Files:**
- Create: `.claude-plugin/marketplace.json`, `.claude-plugin/plugin.json`
- Modify: `.claude/settings.json` (local marketplace + enabled plugin)
- Test: `tests/test_plugin_manifest.py`

**Interfaces:**
- Produces: marketplace name `podcleaner-editor`, plugin name `podcleaner-editor`, plugin source `./`; install command `claude plugin marketplace add IvesPower/podcleaner-editor` then `claude plugin install podcleaner-editor@podcleaner-editor`.

- [ ] **Step 1: Read the current schema** of `marketplace.json` and `plugin.json` in the Claude Code docs (Context7 `/websites/code_claude`, "plugin marketplace reference" and "plugin manifest"); note required fields.
- [ ] **Step 2: Write the failing tests** in `tests/test_plugin_manifest.py`:

```python
def test_marketplace_lists_the_plugin():
    m = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    assert m["name"] == "podcleaner-editor"
    assert [p["name"] for p in m["plugins"]] == ["podcleaner-editor"]

def test_plugin_version_matches_package():
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert plugin["version"] == project["project"]["version"]

def test_repository_enables_its_own_plugin():
    s = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    assert s["enabledPlugins"]["podcleaner-editor@podcleaner-editor"] is True
    assert s["extraKnownMarketplaces"]["podcleaner-editor"]["source"]["source"] == "directory"
```

- [ ] **Step 3: Run** `uv run pytest tests/test_plugin_manifest.py -v`, expect FAIL.
- [ ] **Step 4: Write the files** per the docs read in Step 1; `plugin.json` version `0.1.0` (the current package version), description `"Pre-edit a podcast episode with podcleaner-editor from Claude Code."`, license MIT, repository URL; `.claude/settings.json` gets `"podcleaner-editor": {"source": {"source": "directory", "path": "./"}}` (exact key names per the docs) and the enabled plugin.
- [ ] **Step 5: Run** `uv run pytest tests/test_plugin_manifest.py -v`, expect PASS; then, in a scratch folder, `claude plugin marketplace add <repo path>` and `claude plugin install podcleaner-editor@podcleaner-editor` succeed (manual check, note the output in the PR).
- [ ] **Step 6: Commit** `feat(plugin): publish the repository as a Claude Code plugin / publier le dépôt comme plugin Claude Code`

### Task 6: The `pre-edit` skill

**Files:**
- Create: `skills/pre-edit/SKILL.md`
- Test: `tests/test_plugin_manifest.py` (skill checks)

**Interfaces:**
- Consumes: `pedit run` options (`--voice`, `--film`, `--out`, `--name`, `--dry-run`), `pedit config` output (`episodes_dir`, `speakers`, `output_dir`), Task 4 and 5.

- [ ] **Step 1: Write the failing tests**: `test_skill_frontmatter` (YAML front matter with `name: pre-edit` and a `description` under 1024 characters that contains `pre-edit` and `pré-monte`), `test_skill_uses_only_real_options` (every `--option` in `SKILL.md` is one of `run`'s options, read from `app` via `typer.main.get_command(app).commands["run"].params`).
- [ ] **Step 2: Run** them, expect FAIL (no file).
- [ ] **Step 3: Write `SKILL.md`** with `superpowers:writing-skills` / skill-creator conventions. Required content, in this order:
  1. **When to use**: the user asks to pre-edit, edit, process or "pré-monter" a recorded episode.
  2. **Find the CLI**: in a checkout of this repository (a `pyproject.toml` with `name = "podcleaner-editor"`), `uv run pedit`; else `pedit` on the `PATH`; else print `uv tool install git+https://github.com/IvesPower/podcleaner-editor` and stop.
  3. **Read the settings** with `pedit config` (`episodes_dir`, `speakers`, `output_dir`).
  4. **Find the files**: those or the folder the user named, else the newest WAVs in `episodes_dir` (none set and no file named: ask). Assign by file name (speaker names, `film`) and channel count (`ffprobe`); one stereo WAV = mixed. Ask when ambiguous.
  5. **Confirm**: show the exact command (files, layout, voices, film or not, output folder, dry run or not) and wait for a yes. Full run unless the user asked for a dry run.
  6. **Run** it in the background; do not start it again while it runs; reruns reuse the caches.
  7. **Summarize** in a few lines: output folder and files written, marker count by type (read from the edit file's Timecodes), Claude's status, every `⚠` line, and the Logic Pro import steps from the README.
  8. **On `Error: …`**: quote it and say what to fix; never edit the configuration or any file.
- [ ] **Step 4: Run** `uv run pytest tests/test_plugin_manifest.py -v`, expect PASS. Then try the skill in Claude Code on `samples/pedit` (dry run, then full run): note in the PR that it asked before running and that its summary matches the edit file.
- [ ] **Step 5: Commit** `feat(skills): add the pre-edit skill / ajouter le skill de pré-montage`
- [ ] **Step 6: Docs and PR.** README (en + fr): "Install" in two steps (CLI, then plugin), "Pre-edit from Claude Code" section, `episodes_dir` in "Configure"; CHANGELOG (en + fr). `graphify update .`, open PR 2.

---

## PR 3: `chore/dev-harness`, development skills and contributor setup

### Task 7: `compat-windows` skill

**Files:**
- Create: `.claude/skills/compat-windows/SKILL.md`, `.claude/skills/compat-windows/scripts/check_windows_compat.py`
- Test: `tests/test_compat_script.py`

**Interfaces:**
- Produces: `check_windows_compat.py <folder>…` prints `file:line: message` per problem and exits 1 if any; `find_problems(path: Path) -> list[tuple[int, str]]` for the tests.

- [ ] **Step 1: Write the failing tests** (load the script with `importlib.util.spec_from_file_location`): a file with `open(p)` → one problem `"text file opened without encoding="`; `open(p, "rb")` and `read_text(encoding="utf-8")` → none; `subprocess.run(..., shell=True)` → `"shell=True"`; a string literal `"/Users/x"` or `"C:\\x"` → `"hard-coded path"`.
- [ ] **Step 2: Run** `uv run pytest tests/test_compat_script.py -v`, expect FAIL.
- [ ] **Step 3: Implement** with `ast` (calls to `open`, `Path.open`, `read_text`, `write_text` without `encoding` and not in binary mode; `shell=True` keyword; string constants matching `^(/Users/|/home/|[A-Za-z]:\\)`).
- [ ] **Step 4: Run** the tests, expect PASS; run the script on `src` and fix what it finds (each fix in this commit).
- [ ] **Step 5: Write `SKILL.md`** after podcleaner-clips' `compat-windows`: 1. scan `src`; 2. `require_ffmpeg()`; 3. `test-rapide` in a folder named `Été à l'écran`; 4. latest Windows CI run on `main` (`gh run list --branch main --workflow CI --limit 3`). Description: use before every release or tag, when asked whether it works on Windows, after changes to files, paths, subprocess calls or the CLI.
- [ ] **Step 6: Commit** `chore(skills): add the Windows compatibility check / ajouter la vérification de compatibilité Windows`

### Task 8: `test-rapide` skill

**Files:**
- Create: `.claude/skills/test-rapide/SKILL.md`, `.claude/skills/test-rapide/scripts/smoke_test.py`

**Interfaces:**
- Produces: `smoke_test.py [--recording DIR] [--folder-name NAME]`, one `PASS`/`FAIL` line per check, exit 1 on any failure, everything in a temporary folder deleted at the end.

- [ ] **Step 1: Write the script.** The design said speech clips from `tests/data/`, which does not exist: generate instead, with numpy, 30 s tracks at 48 kHz: voices as tone bursts at different pitches with quiet gaps (one 3 s gap where every track is quiet), a film as a 5 s tone. Three episodes: separate + film, separate without film, mixed (stereo) without film. With `--recording DIR` (default `samples/pedit` when it exists), also run that real recording with its film. Config written to the temp folder with `[claude] enabled = false`; the CLI is run as `uv run pedit … --config <tmp config>` through `subprocess`.
- [ ] **Step 2: Checks per episode**, dry run then full run: the edit file exists and has the `Timecodes` and `Report` sections; full run: every expected `.wav` exists (no `film.wav` without film), all have the same number of frames (`soundfile.info`), the mix is at `-16 ± 1` LUFS and `≤ -1.0` dBTP (`podcleaner_editor.sound.loudness.measure`), `markers.mid` parses (`mido` or the project's reader), the generated silence was shortened (edit file lists one silence); a second dry run's edit file says the tracks were read from the words cache (Report, transcription line).
- [ ] **Step 3: Run it**: `uv run python .claude/skills/test-rapide/scripts/smoke_test.py`, every line `PASS`. Also with `--folder-name "Été à l'écran"`.
- [ ] **Step 4: Write `SKILL.md`** (what it does, how to read a failure, when to use: "test rapide", smoke test, before a PR touching the pipeline, rendering, sound or CLI).
- [ ] **Step 5: Commit** `chore(skills): add the end-to-end smoke test / ajouter le test de bout en bout`

### Task 9: `CLAUDE.md` in English and French, contributor guide

**Files:**
- Create: `CLAUDE.fr.md` (today's `CLAUDE.md`, French)
- Modify: `CLAUDE.md` (English translation), `CONTRIBUTING.md`, `CONTRIBUTING.fr.md`

- [ ] **Step 1: `CLAUDE.fr.md`** = the current `CLAUDE.md`, with: the rule "Ce fichier-ci est en français uniquement" replaced by "`CLAUDE.md` (anglais) et `CLAUDE.fr.md` (français) suivent la même règle : l'un change, l'autre aussi" ; new lines in "Règles du dépôt": never commit a real recording (`samples/` is a local link outside git), what fast tests may use (already in "Points de vigilance", keep it there), how a milestone is built (design `docs/superpowers/specs/…-design.md` + `.fr.md`, plan in `docs/superpowers/plans/` en + fr, tests first, one PR per part); the skills list (`pre-edit`, `test-rapide`, `compat-windows`, graphify); the command list updated (`--film` optional, `episodes_dir`).
- [ ] **Step 2: `CLAUDE.md`** = faithful English translation of `CLAUDE.fr.md`, with a first line linking the French version. Keep the French words that are speech to recognize (« Claude », « couper », « euh »…) as they are.
- [ ] **Step 3: CONTRIBUTING (en + fr)**: new section "Develop with Claude Code / Développer avec Claude Code" covering: trust the folder, then `claude plugin install superpowers@superpowers-marketplace --scope project` (and the three others listed in `.claude/settings.json`); the MCP servers in `.mcp.json` and the `GITHUB_PERSONAL_ACCESS_TOKEN` variable; the hooks (Ruff + fast tests after each `.py` edit, graphify guards) and that they fail without blocking when `uv` or `graphify` are missing; the skills and when to use them; the milestone workflow. Keep the existing graphify section, moved under it.
- [ ] **Step 4: Check**: open a fresh clone of the branch in Claude Code; the plugins are offered, the hooks run; note it in the PR.
- [ ] **Step 5: Commit** `docs(contributing): Claude Code setup in English and French / environnement Claude Code en anglais et en français`
- [ ] **Step 6:** `graphify update .`, open PR 3.

---

## PR 4: `docs/m6-roadmap-spec`, spec, roadmap, README

### Task 10: Bring the docs in line

**Files:** `docs/spec.md`, `docs/spec.fr.md`, `docs/superpowers/plans/2026-11-05-roadmap.md` + `.fr.md`, `README.md` + `README.fr.md`

- [ ] **Step 1: Spec (en + fr)**: optional film track in "Recording layouts" and "Outputs"; "Architecture": the `skills/` folder holds `pre-edit` only, shared as a plugin; "Development tools": project skills `test-rapide` and `compat-windows`, Auphonic comparison dropped (Auphonic no longer used), the contributor setup.
- [ ] **Step 2: Roadmap (en + fr)**: the M6 and M7 rows were written with this plan; check them against what was built.
- [ ] **Step 3: README (en + fr)**: "What it will do" → "What it does"; check every section against the code (commands, outputs, Claude, learn).
- [ ] **Step 4: Commit** `docs: bring the spec, roadmap and README in line with M6 / aligner cahier des charges, feuille de route et README sur M6`, open PR 4.

---

## Julien's checks (before PR 5)

- [ ] Full run (`pre-edit` skill) on a real episode; Julien listens to the studio sound (filters, two DeepFilterNet passes, gate). Any setting to change → its own `fix/…` PR.
- [ ] In Logic Pro: import the MIDI markers file, then the markers from the mix WAV; note which works. README "Importing into Logic Pro" (en + fr) keeps the working method (in PR 5 or its own PR).

## PR 5: `chore/release-1.0.0`

### Task 11: Version 1.0.0

**Files:** `pyproject.toml`, `.claude-plugin/plugin.json`, `CHANGELOG.md`, `CHANGELOG.fr.md`, `uv.lock`, roadmap (en + fr)

- [ ] **Step 1:** Version `1.0.0` in `pyproject.toml` and `plugin.json`; `uv lock`; `uv run pytest tests/test_plugin_manifest.py -v` PASS.
- [ ] **Step 2:** CHANGELOG (en + fr): `[Unreleased]` → `[1.0.0] - <date>`, add the comparison links at the bottom; a short summary paragraph at the top of the section (what the tool does, voice-only support, the plugin).
- [ ] **Step 3:** Roadmap: M6 "done".
- [ ] **Step 4:** Run `uv run pytest`, `uv run ruff check`, `uv run ruff format --check`, the `compat-windows` skill and `test-rapide`; all green.
- [ ] **Step 5:** Commit `chore(release): 1.0.0 / version 1.0.0`, open PR 5. Draft the GitHub release notes (en then fr, from the CHANGELOG section) in the PR description. **Julien tags `v1.0.0` and publishes the release after merging.**
