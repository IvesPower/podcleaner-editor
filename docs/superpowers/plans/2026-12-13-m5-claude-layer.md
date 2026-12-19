# M5: the Claude layer, implementation plan

[Français](2026-12-13-m5-claude-layer.fr.md) · **English**

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** when Claude Code is logged in, `pedit run` (with or without `--dry-run`) asks Claude's opinion on the "euh"s, the overlaps and the doubtful spoken instructions, and has it find what should be fixed or removed (`Suggestion` and `Theme song` markers). `pedit learn` turns an edited episode into cut examples.

**Architecture:**
- `claude_cli.py` gains `ClaudeClient`: one `claude -p` call per question, enforced JSON answer, count of calls, time and tokens, answer cache, stop after the first error.
- The new `advice/` package has one module per kind of question: `fillers.py`, `overlaps.py`, `markers.py`, `suggestions.py`, with `sentences.py` (the transcript as sentences), `examples.py` (cut examples and raw / edit alignment), `report.py` (the log of opinions) and `stage.py` (the step that chains them).
- `analyze()` calls `advise()` after the rules and before the cuts are computed. Without a client, nothing changes.

**Tech Stack:** the same as M4; nothing new (`difflib` and `hashlib` from the standard library, `rapidfuzz` already there).

**Spec:** [M5 design](../specs/2026-12-13-m5-claude-layer-design.md) · [`docs/spec.md`](../../spec.md) (the French spec is authoritative)

**Outside this plan:** part 5 of the design (sound settings by Claude). It will get its own short design and its own plan after listening to M4.

## Global Constraints

- The constraints of M1 to M4 still hold (platforms, `pathlib`, UTF-8, English in code and outputs, commits and docs in both languages, fast tests without a model or network, ffmpeg allowed).
- Never an API key or the `anthropic` SDK. The CLI is launched through `claude_cli.run_cli` (temporary folder, no `ANTHROPIC_API_KEY`) with exactly: `-p --output-format json --model <model> --system-prompt <system> --json-schema <schema> --tools "" --no-session-persistence --setting-sources "" --strict-mcp-config`, the text on standard input.
- Everything works without Claude: `[claude] enabled = false`, CLI missing or not logged in, or an error → today's rules, and the report says why. After the first error, no more calls in the run.
- An opinion from Claude never unblocks a cut the signal forbids, and a suggestion never cuts the audio.
- Instructions to Claude in English; the transcript sent stays in French.
- Fast tests replace the CLI with a fake runner (`Runner`); no test calls the real Claude.
- Cut examples never go in the repository: `platformdirs.user_data_dir("podcleaner-editor")/cut_examples.jsonl`.
- Markers named by their type only: `Suggestion`, `Theme song`.
- Values set by this plan: 300 s per call; suggestion slices of 900 s overlapping by 60 s; at most 60 examples and 30,000 characters of examples per call, most recent first; a sentence ends on `.`, `?`, `!`, `…` or a pause ≥ 0.7 s, and lasts at most 30 s; a removed passage becomes an example from 3 words or 1 s; loose instruction rule score: 60.

## Review Focus

1. **Claude answers nonsense**: sentence or item numbers that do not exist, reversed, duplicated, an empty answer or one without the expected field. Each invalid item is ignored, the rest is kept, the run does not crash. Tests in tasks 3, 4, 5 and 7.
2. **Claude fails partway** (time limit on slice 5 of 8, the CLI logs out): the answers already received stay, no more calls afterwards, and `### Claude's opinions` says which slices are missing and why. Tests in tasks 1 and 7.
3. **A second run on the same episode**: no call to Claude (everything from the cache) and the same edit file, date aside. An unreadable cache starts afresh without an error. Test in task 1.
4. **An episode without speech, without "euh", without overlaps or without examples**: no useless call (no empty question), no crash. Tests in tasks 3, 4, 5, 7 and 8.
5. **`pedit learn` run again on the same episode**, or with an edit that does not come from the raw: no duplicates (the episode's examples are replaced); if almost nothing aligns, a clear error rather than hundreds of false examples. Tests in task 6.

---

### Task 1: the Claude client, its cache and the log of opinions

**Files:** `src/podcleaner_editor/claude_cli.py`, `src/podcleaner_editor/advice/__init__.py`, `src/podcleaner_editor/advice/report.py`, `tests/test_claude_cli.py`, `tests/test_advice_report.py`

**Interfaces:**
- `advice/report.py`:
  - `Opinion(kind: str, start: float, end: float, track: str, answer: str, reason: str)` (frozen); `kind` is `"hesitation"`, `"overlap"`, `"marker"`, `"suggestion"` or `"theme"`.
  - `Usage(calls: int = 0, cached: int = 0, seconds: float = 0.0, input_tokens: int = 0, output_tokens: int = 0)` (frozen), with `__add__`.
  - `ClaudeReport(status: str, usage: dict[str, Usage], opinions: tuple[Opinion, ...], missing: tuple[str, ...])` (frozen); `missing` lists what got no answer (e.g. `"suggestions, slice 5 of 8"`).
- `claude_cli.py`:
  - `ClaudeClient(cli: str | None, model: str, *, cache_path: Path | None = None, runner: Runner = run_cli, timeout_s: float = 300.0)`.
  - `ClaudeClient.from_settings(settings: Settings, cache_path: Path | None) -> ClaudeClient`: `None` as `cli` and a `status` saying why when `claude_enabled` is false, the CLI is missing or not logged in (`cli_logged_in` false; `None` = try anyway).
  - `ClaudeClient.ask(kind: str, system: str, prompt: str, schema: dict) -> dict | None`.
  - `ClaudeClient.available: bool`, `ClaudeClient.status: str`, `ClaudeClient.usage: dict[str, Usage]`.

- [ ] Failing tests in `tests/test_claude_cli.py`, with a fake runner returning the CLI's JSON output:
  - `test_ask_reads_structured_output`: `{"structured_output": {"a": 1}, "usage": {"input_tokens": 10, "cache_read_input_tokens": 5, "output_tokens": 3}, "duration_ms": 1200}` → `{"a": 1}`; `usage["x"] == Usage(calls=1, seconds=1.2, input_tokens=15, output_tokens=3)`.
  - `test_ask_falls_back_to_result_json`: without `structured_output`, `"result": "{\"a\": 1}"` → `{"a": 1}`.
  - `test_ask_passes_the_exact_flags`: the arguments received are `[cli, "-p", "--output-format", "json", "--model", model, "--system-prompt", system, "--json-schema", json.dumps(schema), "--tools", "", "--no-session-persistence", "--setting-sources", "", "--strict-mcp-config"]`, and the text arrives on standard input.
  - `test_first_error_stops_asking`: for each case (`is_error: true`, unreadable output, `subprocess.TimeoutExpired`, `OSError`), `ask` returns `None`, `available` turns false, `status` starts with `"Stopped after an error"` and gives the cause; a second `ask` does not call the runner.
  - `test_answers_are_cached`: two clients on the same `cache_path`; the same question to the second does not call the runner, returns the same answer and counts `cached=1, calls=0`. Another question (other model, other text) calls the runner.
  - `test_broken_cache_starts_afresh`: a cache that is not JSON is ignored, then rewritten.
  - `test_from_settings_status`: `claude_enabled=False` → `status == "Turned off ([claude] enabled = false)."` and no call; CLI missing → `"Claude Code is not installed."`; not logged in → `"Claude Code is not logged in (run: claude auth login)."`.
- [ ] Implement. Cache key: `sha256` of `json.dumps([model, system, prompt, schema], sort_keys=True)`; file `{"version": 1, "answers": {key: answer}}`, written under a temporary name then renamed, like `words_cache.save_words`. A CLI answer that is not a `dict` is an error. Only valid answers go to the cache.
- [ ] `test_usage_adds_up` in `tests/test_advice_report.py`.
- [ ] `uv run pytest` and `uv run ruff check` pass; commit `feat(claude): a Claude client with a cache and usage counts / un client Claude avec cache et compte de consommation`.

### Task 2: the transcript as sentences

**Files:** `src/podcleaner_editor/advice/sentences.py`, `tests/test_sentences.py`

**Interfaces:**
- `Sentence(number: int, track: str, start: float, end: float, text: str, first_word: int, last_word: int)` (frozen); `first_word`/`last_word` are indexes into its track's words.
- `split_sentences(words: dict[str, list[Word]], *, pause_s: float = 0.7, max_s: float = 30.0) -> list[Sentence]`: the sentences of every track, sorted by start, numbered from 1.
- `render_numbered(sentences: Sequence[Sentence], *, speakers: bool, film: Sequence[Interval] = ()) -> str`: one line per sentence, `"[12] 03:21.4 Julien: text"` (without `Julien: ` when `speakers` is false), followed by ` (film clip playing)` when the sentence overlaps a clip.

- [ ] Failing tests:
  - `test_splits_on_punctuation_and_pauses`: `"Bonjour." "Ça va ?"` → 2 sentences; two words 0.8 s apart → 2 sentences; 0.5 s apart → 1.
  - `test_long_sentence_is_cut_at_max_s`: 40 words over 40 s without punctuation or pause → 2 sentences, none longer than 30 s.
  - `test_tracks_are_interleaved_and_numbered`: two tracks → sentences sorted by start, numbers 1, 2, 3… without gaps, correct `track`.
  - `test_render_numbered`: the exact format above, with and without the first name, with the clip mention.
  - `test_no_words` → `[]`.
- [ ] Implement; tests and Ruff pass; commit `feat(claude): split the transcript into numbered sentences / découper la transcription en phrases numérotées`.

### Task 3: the opinion on the "euh"s

**Files:** `src/podcleaner_editor/detect/fillers.py`, `src/podcleaner_editor/advice/fillers.py`, `src/podcleaner_editor/pipeline.py` (`markers_of`), `src/podcleaner_editor/report/markdown.py` (`_hesitations`), `tests/test_advice_fillers.py`, `tests/test_pipeline.py`, `tests/test_markdown.py`

**Interfaces:**
- `Filler` gains `flagged: bool = True`: `False` for an "euh" left in the audio by Claude, which gets no marker and no row in the flagged table.
- `judge_fillers(fillers: Sequence[Filler], words: dict[str, list[Word]], client: ClaudeClient) -> tuple[list[Filler], list[Opinion]]`.

- [ ] Failing tests:
  - `test_only_cut_fillers_are_sent`: three "euh"s, one already flagged by the rule (`cut is None`); the text sent holds only the two cut ones, numbered 1 and 2, each with its sentence (`split_sentences`) and the "euh" in brackets.
  - `test_keep_leaves_the_filler_in_the_audio`: answer `{"items": [{"number": 1, "decision": "keep", "reason": "Breaks the rhythm"}, {"number": 2, "decision": "cut", "reason": "Isolated"}]}` → the first has `cut=None`, `flagged=False`, `reason == "Kept by Claude: Breaks the rhythm"`; the second stays cut; two `Opinion(kind="hesitation", …)`.
  - `test_invalid_items_are_ignored`: number 7 that does not exist, a duplicated number, an unknown decision → ignored; those "euh"s keep the rule's decision.
  - `test_no_answer_keeps_the_rule`: `ask` returns `None` → the same `Filler`s, no opinion.
  - `test_nothing_to_judge_asks_nothing`: no cut "euh" → the runner is not called.
  - `test_unflagged_filler_has_no_marker` (`test_pipeline.py`): `markers_of` places no `Hesitation` for `flagged=False`.
  - `test_kept_fillers_are_not_in_the_flagged_table` (`test_markdown.py`).
- [ ] Implement. Instructions: judge whether cutting the "euh" keeps a natural sentence; schema `{"items": [{"number": int, "decision": "cut"|"keep", "reason": str}]}`. One call for every "euh" of the episode, `kind="hesitations"`.
- [ ] Tests and Ruff pass; commit `feat(claude): Claude judges the hesitations to cut / Claude juge les hésitations à couper`.

### Task 4: sorting the overlaps

**Files:** `src/podcleaner_editor/advice/overlaps.py`, `tests/test_advice_overlaps.py`

**Interfaces:**
- `sort_overlaps(events: Sequence[Event], words: dict[str, list[Word]], client: ClaudeClient) -> tuple[list[Event], list[Opinion]]`: returns the events without the backchannels (other types untouched).

- [ ] Failing tests:
  - `test_overlap_text`: for each `OVERLAP` `Event`, the text sent holds the number, the track trying to speak (`event.track`), its words during `[start, end]`, and the other track's sentence that contains `start`.
  - `test_backchannel_is_removed`: answer `{"items": [{"number": 1, "decision": "backchannel", "reason": "Just 'ouais'"}]}` → the event goes, one `Opinion(kind="overlap", answer="backchannel")`; `attempt` → the event stays, with an opinion.
  - `test_other_events_untouched`, `test_invalid_items_are_ignored`, `test_no_overlap_asks_nothing`, `test_no_answer_keeps_every_overlap`.
- [ ] Implement; one call, `kind="overlaps"`; schema `{"items": [{"number": int, "decision": "attempt"|"backchannel", "reason": str}]}`.
- [ ] Tests and Ruff pass; commit `feat(claude): Claude sets backchannels aside from the overlaps / Claude écarte les relances des chevauchements`.

### Task 5: doubtful spoken instructions

**Files:** `src/podcleaner_editor/config.py`, `src/podcleaner_editor/detect/markers.py`, `src/podcleaner_editor/advice/markers.py`, `tests/test_markers.py`, `tests/test_advice_markers.py`, `tests/test_config.py`

**Interfaces:**
- Setting `marker_loose_score: float = 60.0`, TOML `[markers] loose_score`, comment `With Claude: a word this close to the trigger is shown to Claude as a possible instruction.`
- `MarkerCandidate(track: str, first: int, last: int)` (frozen) in `detect/markers.py`: indexes into the track's words.
- `find_marker_candidates(words: list[Word], track: str, kept: Sequence[Marker], settings: Settings) -> list[MarkerCandidate]`: a word whose `fuzz.ratio` to the trigger is ≥ `marker_loose_score`, anywhere in the sentence, followed within `marker_max_s` by a word from `cut_words` or `clip_words`; the candidate runs from that word (or the "dis" before it) to the action word, extended to the sentence end or pause like `_end`. Passages already covered by a strict-rule marker are left out.
- `review_candidates(candidates: Sequence[MarkerCandidate], words: dict[str, list[Word]], client: ClaudeClient) -> tuple[list[Event], list[Opinion]]`.

- [ ] Failing tests:
  - `test_loose_rule_finds_what_the_strict_rule_misses`: "alors Claude on va couper ce passage" (call not at a sentence start) and "dis Clode, supprime ça" (score between 60 and 80) are candidates; "Claude Chabrol a tourné" without an action word is not; an instruction already found by `find_markers` is not.
  - `test_candidate_becomes_a_marker`: answer `{"items": [{"number": 1, "decision": "cut_request", "first_word": 2, "last_word": 6, "reason": "…"}]}` (words numbered in the text sent) → an `Event(CUT_REQUEST, start of word 2, end of word 6, track, "Claude: …", source="claude")`; `clip_to_add` → `CLIP_TO_ADD`; `none` → nothing, one opinion.
  - `test_word_numbers_outside_the_candidate_are_ignored`, `test_no_candidate_asks_nothing`.
  - `test_loose_score_read_from_toml`; the template round trip still holds.
- [ ] Implement; one call, `kind="markers"`. Claude's instructions are never cut from the audio, even with `cut_instructions = true`.
- [ ] Tests and Ruff pass; commit `feat(claude): Claude recognizes badly worded spoken instructions / Claude reconnaît les consignes vocales mal formulées`.

### Task 6: cut examples and `pedit learn`

**Files:** `src/podcleaner_editor/advice/examples.py`, `src/podcleaner_editor/pipeline.py`, `src/podcleaner_editor/cli.py`, `tests/test_examples.py`, `tests/test_cli.py`

**Interfaces:**
- `CutExample(episode: str, fingerprint: str, text: str, before: str, after: str, duration_s: float, added_on: str)` (frozen); `before`/`after`: up to 15 words on each side.
- `fingerprint(path: Path) -> str`: `f"{path.name}:{size}:{first 16 hex characters of the sha256 of the first MiB}"`.
- `removed_passages(raw: list[Word], edited: list[Word], episode: str, fingerprint: str, added_on: str) -> list[CutExample]`: `difflib.SequenceMatcher(None, a, b, autojunk=False)` on the normalized words (`normalize`, empty words dropped); a `delete` passage, or a `replace` whose raw side has at least 3 more words, becomes an example if it is ≥ 3 words or ≥ 1 s; the edit's additions (`insert`) are ignored.
- `examples_path() -> Path`: `user_data_dir("podcleaner-editor") / "cut_examples.jsonl"`.
- `load_examples(path: Path, exclude: Collection[str] = ()) -> list[CutExample]`: most recent first, without those whose `fingerprint` is in `exclude`; unreadable lines ignored.
- `save_examples(path: Path, examples: Sequence[CutExample]) -> None`: replaces the examples with the same `fingerprint`, keeps the others, written under a temporary name then renamed.
- `pipeline.learn(raw: Sequence[Path], edited: Path, name: str, settings: Settings, *, transcriber: Transcriber | None = None, progress=…) -> int`: transcribes each whole file (VAD then passages, as in `analyze`, words cache in `user_cache_dir("podcleaner-editor")/learn/`), interleaves the raw voices' words by start, saves and returns the number of examples. `EditorError("The edit does not match the raw: only N% of its words were found in it.")` if less than 50 % of the edit's words align.
- CLI: `pedit learn --raw <wav> [--raw <wav>] --edited <wav> [--name <name>] [--config …]`; default name: the edit's file name without extension; prints `Learned N cut examples from <name> (<path>).`

- [ ] Failing tests:
  - `test_removed_passage_becomes_an_example`: raw "a b c d e f g h", edit "a b g h" → one example, `text == "c d e f"`, `before == "a b"`, `after == "g h"`.
  - `test_small_differences_are_ignored`: one word changed or removed alone → no example; two words removed lasting 1.2 s → one example.
  - `test_insertions_are_ignored`: a theme song added in the edit gives nothing.
  - `test_examples_round_trip_and_replace`: save two episodes, then the first again with a single example → 1 + the second's examples; `load_examples(exclude={fp1})` returns only the second; a broken line is ignored.
  - `test_fingerprint_changes_with_content`.
  - `test_learn_rejects_an_unrelated_edit` (fake transcriber, two unrelated texts) → `EditorError`.
  - `test_learn_command` (`test_cli.py`, fake transcriber through `monkeypatch`): exit code 0 and the printed line.
- [ ] Implement; tests and Ruff pass; commit `feat(learn): learn cut examples from an edited episode / apprendre des exemples de coupes d'un épisode monté`.

### Task 7: cut suggestions and the theme song

**Files:** `src/podcleaner_editor/events.py`, `src/podcleaner_editor/advice/suggestions.py`, `tests/test_suggestions.py`

**Interfaces:**
- `EventType.THEME_SONG = "Theme song"`.
- `SUGGESTION_KINDS = ("spoken_cut_request", "mistake", "backchannel", "false_start", "spoiler", "off_topic", "repetition", "other")`.
- `slices(sentences: Sequence[Sentence], *, length_s: float = 900.0, overlap_s: float = 60.0) -> list[list[Sentence]]`: a sentence belongs to each slice it starts in; the next slice starts `length_s - overlap_s` later.
- `examples_text(examples: Sequence[CutExample], *, max_count: int = 60, max_chars: int = 30_000) -> str`.
- `suggest_cuts(sentences: Sequence[Sentence], film: Sequence[Interval], examples: Sequence[CutExample], client: ClaudeClient, *, speakers: bool) -> tuple[list[Event], list[Opinion], list[str]]`: `SUGGESTION` events and at most one `THEME_SONG`, opinions, missing slices.

- [ ] Failing tests:
  - `test_slices_overlap`: sentences every 10 s over 30 min → 3 slices, the 2nd starts at 840 s, every sentence in at least one slice.
  - `test_suggestion_event`: answer `{"passages": [{"first": 3, "last": 5, "kind": "mistake", "confidence": "sure", "reason": "Wrong actor, corrected right after"}], "opening_end": 2}` on the 1st slice → an `Event(SUGGESTION, start of sentence 3, end of sentence 5, track of sentence 3, "Claude (mistake, sure): Wrong actor, corrected right after", source="claude")` and an `Event(THEME_SONG, end of sentence 2, end of sentence 2, …)`.
  - `test_opening_end_only_from_the_first_slice`.
  - `test_invalid_passages_are_ignored`: numbers outside the slice, `first > last`, unknown kind or confidence → ignored.
  - `test_passages_on_film_clips_are_dropped`.
  - `test_overlapping_slices_are_merged`: the same suggestion returned by two neighbouring slices → one event.
  - `test_failure_keeps_earlier_slices`: the 3rd slice fails → the suggestions of the 1st and 2nd stay, `missing == ["suggestions, slice 3 of 3"]`, no more calls.
  - `test_examples_text_limits`: 100 examples → at most 60, and at most 30,000 characters, most recent first; no example → a sentence saying so.
  - `test_no_sentence_asks_nothing`.
- [ ] Implement. Instructions: the role (the podcast's editor), the show's format (opening sentence of three statements, then the theme song), Julien's kinds of cuts with one example each (the design's table), "flag only what Julien would likely cut, not everything debatable", then the examples and the numbered slice (`render_numbered`). Schema: `{"passages": [{"first": int, "last": int, "kind": enum, "confidence": "sure"|"maybe", "reason": str}], "opening_end": int|null}`. `kind="suggestions"`.
- [ ] Tests and Ruff pass; commit `feat(claude): Claude suggests what to fix or remove / Claude suggère ce qu'il faut corriger ou retirer`.

### Task 8: the step in the chain, the edit file, the CLI

**Files:** `src/podcleaner_editor/advice/stage.py`, `src/podcleaner_editor/pipeline.py`, `src/podcleaner_editor/report/markdown.py`, `tests/test_stage.py`, `tests/test_pipeline.py`, `tests/test_markdown.py`

**Interfaces:**
- `Advice(fillers: list[Filler], events: list[Event], report: ClaudeReport)` (frozen).
- `advise(episode: Episode, words: dict[str, list[Word]], fillers: list[Filler], events: list[Event], film: Sequence[Interval], examples: Sequence[CutExample], client: ClaudeClient, settings: Settings, progress=…) -> Advice`: chains `judge_fillers`, `sort_overlaps` (`separate` only), `review_candidates`, `suggest_cuts`; stops asking as soon as `client.available` is false; builds the `ClaudeReport`.
- `analyze(…, client: ClaudeClient | None = None, examples: Sequence[CutExample] = ())`: without `client`, or without a transcript, no change; otherwise `advise()` right after `_outside_instructions`, before `speech_cuts` is computed.
- `AnalysisResult` gains `claude: ClaudeReport | None = None`.
- `run()` creates `ClaudeClient.from_settings(settings, out_dir / f"{episode.name}.claude.json")` and loads `load_examples(examples_path(), exclude={fingerprint(t.info.path) for t in episode.voices})`.

- [ ] Failing tests:
  - `test_advise_runs_each_kind_once`: a fake runner answering by `kind`; four calls with `separate`, three with `mixed` (no overlaps).
  - `test_advise_stops_after_an_error`: the 1st question fails → no other call, `report.status` says so, everything stays as the rules decided.
  - `test_analyze_without_client_is_unchanged`: the same `AnalysisResult` as today on the generated test audio.
  - `test_claude_events_reach_the_markers` (`test_pipeline.py`): a `SUGGESTION` and a `THEME_SONG` give `Suggestion` and `Theme song` markers in `markers_of`.
  - `test_run_excludes_the_episode_examples`: an example whose fingerprint is one of the episode's voices is not in the text sent.
  - `test_second_run_asks_nothing`: two `run(…, dry_run=True)` in a row → the runner is only called during the first.
  - `test_claude_section` (`test_markdown.py`): `### Claude's opinions` holds the status line, a table `| Question | Calls | From cache | Time | Input tokens | Output tokens |`, the missing parts, then `| Original | Final | Track | Question | Opinion | Reason |` for each opinion; without Claude, the status line only (`None: processed without Claude.` stays when `claude` is `None`).
- [ ] Implement; fast tests, `uv run pytest -m slow` (without Claude: test recording unchanged) and Ruff pass; commit `feat(claude): ask Claude during the analysis and report its opinions / demander l'avis de Claude pendant l'analyse et l'écrire dans le fichier de montage`.

### Task 9: real trial and documentation

**Files:** `README.md`, `README.fr.md`, `CHANGELOG.md`, `CHANGELOG.fr.md`, `CLAUDE.md`, `docs/spec.md`, `docs/spec.fr.md`, `docs/superpowers/plans/2026-11-05-roadmap.md`, `docs/superpowers/plans/2026-11-05-roadmap.fr.md`

- [ ] On `samples/pedit`, with Claude logged in: `uv run pedit run … --dry-run`. The 3 overlaps, 3 markers and 6 "euh"s expected stay, or each change has its reason in `### Claude's opinions`. Run again: no call.
- [ ] On *The Night Before* (no film track: a silent WAV of the same length made by ffmpeg, in the temporary folder): `uv run pedit learn --raw "<raw>" --edited "<edit>"` then `uv run pedit run --voice "<raw>" --film <silence> --out <temporary folder> --dry-run`. Count Julien's cuts found and the suggestions with no cut, note the calls, time and tokens, and give the list to Julien for his opinion.
- [ ] Documentation in both languages: `pedit learn` and the `### Claude's opinions` section in the README, the changelog, `CLAUDE.md` (commands, decisions), the roadmap's M5 row (done, with the measurements from *The Night Before*) and the spec's "Cut suggestions" row (markers, no cut).
- [ ] `graphify update .`; commit `docs(claude): document the Claude layer and pedit learn / documenter la couche Claude et pedit learn`.
