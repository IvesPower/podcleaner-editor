# M5: the Claude layer, design

[Français](2026-12-13-m5-claude-layer-design.fr.md) · **English**

Dec 13, 2026 · Julien and Claude · Spec: [`docs/spec.md`](../../spec.md) · Roadmap: [`2026-11-05-roadmap.md`](../plans/2026-11-05-roadmap.md)

## Why

Editing a 1 h 45 episode starts with listening to all of it to find what to fix or remove. Julien wants Claude to do that search: **Claude reads the transcript and puts markers in the edit file and in Logic Pro where something should be fixed or removed, with the reason**. Julien stays in charge: he listens to each marker and decides.

The other uses planned by the spec stay in the milestone (Julien's choice, Dec 13, 2026):

1. judge whether an "euh" can be cut without breaking the sentence;
2. set backchannels ("oui", "mmh") and laughs aside from the overlaps;
3. recognize spoken instructions that are badly worded or badly transcribed;
4. **find what should be fixed or removed** (the heart of the milestone);
5. choose the sound settings from each track's measurements.

## What Julien cuts: the episode *The Night Before*

Julien edited *The Night Before* by hand (raw: one stereo WAV of both voices, 1 h 46 min 13 s; edit: 1 h 45 min 03 s, with the theme song and 16 film clips added). Both versions were transcribed (mlx-whisper large-v3-turbo, ~8 min each, ~23,500 words) and compared word by word. About 85 s were removed. What goes:

| Kind of cut | Examples in the raw |
| --- | --- |
| Cut request said in passing, without "dis Claude" | "non on va l'effacer ça" (~8 min, ~19 s removed around it), "ah bah fallait pas le dire ça, tu le couperas" (1 h 45) |
| Mistake, then correction | "Pour moi Sex Friends c'est le film avec Vince Vaughn et Jennifer Aniston. Ah non c'est La Rupture ça pardon. Ah non c'est Ashton Kutcher. Une chance sur deux." (~32 min, ~30 s removed) |
| Backchannels and small agreements | "ouais ouais et", "oui bah oui", "ouais ok bah", "oh oui oui clairement" |
| A film line said again or heard in the mics, where the clip is inserted | "félicitations vous allez passer la meilleure soirée de votre vie…", "Un juif a encore crucifié le Messie !" |
| Information not to give | "on arrive bientôt à la fin de la saison, il nous reste un épisode" |
| False starts and sentence fragments | "parce que… Alors,", "et du coup elle lui dit casse-toi" |
| Small digressions | part of the aside on the Switch 2 updates |

The show's format matters too: each episode opens with a sentence of three statements, then comes the theme song (`music/generique pizza ananar_1.wav`, placed by hand).

## Goals, non-goals, anti-goals

**Goals**

- `Suggestion` markers where something should be fixed or removed, with the reason in the edit file, guided by Julien's real cuts.
- A `Theme song` marker at the end of the opening sentence.
- "Euh"s cut or kept by meaning, overlaps without the backchannels, spoken instructions recognized whatever their wording.
- Every opinion from Claude written in the edit file, with the number of calls, the time and the tokens used.
- A `pedit learn` command that turns each edited episode into examples.

**Non-goals**

- Claude cuts nothing by itself for suggestions: it places markers.
- Claude does not listen to the audio: it reads the transcript and the measurements.
- No automatic insertion of the theme song or of the film clips.
- No API key, no `anthropic` SDK.

**Anti-goals** (what would make the milestone fail even if it "works")

- Dozens of useless suggestions per episode: Julien would stop reading them. There is no ideal number (it depends on the episode): accuracy is what counts.
- A run without Claude that behaves differently from today.
- An opinion from Claude that allows a cut the signal forbids (other speech, film).
- Hundreds of calls that take half an hour or drain the subscription.

## Constraints

- Claude is reached through the logged-in Claude Code CLI (subscription), launched without tools, without a kept session, without settings or MCP, from a temporary folder and without `ANTHROPIC_API_KEY` (as in podcleaner-clips, without its API path). After an error, Claude is not asked again for the rest of the run.
- Everything works without Claude: each use falls back to today's rule.
- Works with both recording layouts (`separate`, `mixed`); overlaps only exist with `separate`.
- Fast tests without a model or network: the CLI is replaced by a fake runner.
- macOS and Windows, paths through `pathlib`, text in `utf-8`.
- Code and outputs in English; the instructions to Claude are in English, the transcript sent stays in French.

## Approaches considered

| Approach | What it does | For | Against |
| --- | --- | --- | --- |
| **A. One call per kind of question, batched** (chosen) | All the "euh"s in one call, all the overlaps in another, etc.; suggestions read the episode in ~15 min slices | Ten to twenty calls, a few minutes; each answer can be checked; an error loses only one kind of opinion | Slicing to handle for the suggestions |
| B. One big call | The whole transcript and every question at once | The fewest calls | Huge answer, hard to check; less careful reading over 1 h 45; one error loses everything |
| C. One call per item | One call per "euh", per overlap… (as in podcleaner-clips) | Simplest to write | Several hundred calls, 20 to 40 min per episode, a lot of subscription |

Julien chose **A** on Dec 13, 2026.

## Design

### The Claude client

`claude_cli.py` keeps `find_cli`, `cli_logged_in` and `run_cli`, and gains a client (`ClaudeClient`) that:

- asks a question: system prompt, text, JSON schema of the answer → a `dict`, or `None`;
- runs `claude -p --output-format json --model <[claude] model> --system-prompt … --json-schema … --tools "" --no-session-persistence --setting-sources "" --strict-mcp-config`, with the text on standard input and a time limit per call;
- reads `structured_output` (otherwise `result` decoded as JSON);
- after the first error (CLI missing or not logged in, time limit, `is_error`, unreadable answer), stops asking Claude for the rest of the run and keeps a warning;
- counts for each kind of question: calls, time spent, input and output tokens read from the CLI's answer (`usage`).

`[claude] enabled = false` turns it all off. `init` already checks the login (M1): nothing to add.

### Where Claude comes in

A **Claude's opinions** step is added at the end of `analyze()`, after the rules and before the cuts are computed. It receives each track's words, the events, the "euh"s and the measurements, and returns the same objects, changed, plus the log of opinions. It also runs with `--dry-run`, which is meant for reading the report.

The opinions are kept in a cache next to the words cache, keyed by what was sent (the text of the questions, the model): running `run` again on the same episode asks Claude nothing.

### 1. The "euh"s

- **Sent**: each "euh" the rule would cut, with its sentence (its track, a few words before and after, like the current report's context, widened to the sentence).
- **Asked**: for each, `cut` or `keep`, and a short reason.
- **Applied**: `keep` leaves the "euh" in the audio, without a marker in Logic (there is nothing to check); it only appears in the log of opinions with Claude's reason. `cut` leaves it cut. Claude does not see the "euh"s the signal forbids cutting (other speech, film, too long): it cannot unblock them.
- **Fallback**: today's rule.

### 2. The overlaps (separate tracks)

- **Sent**: each attempt found, with the words of the person trying to speak during the attempt and the sentence of the person holding the floor.
- **Asked**: `attempt` (a real attempt to take the floor) or `backchannel` (backchannel, agreement, laugh), and a reason.
- **Applied**: a backchannel leaves the timecodes and the markers, but stays in the log of opinions so that Julien can check it.
- **Fallback**: every overlap kept, as today.

### 3. Spoken instructions

- **Sent**: the sentences a wider rule finds but the strict rule does not keep. These are sentences where a word looks like the trigger without reaching `min_score`, or whose call is not at the start of a sentence, or that lack the action verb but contain a word from `cut_words`/`clip_words` within the following `max_s`. The thresholds of this wider rule are to be tuned on the test recordings.
- **Asked**: `cut_request`, `clip_to_add` or `none`, with the first and last word of the instruction (numbered in the text sent), and a reason.
- **Applied**: a `Requested cut` or `Clip to add` marker (source `claude`), like the rule's; the instruction stays in the audio (`cut_instructions = false`).
- **Fallback**: only the strict rule's instructions.

Cut requests said in passing, without a call to Claude ("on va l'effacer ça"), are found by the suggestions (part 4), not here.

### 4. Cut suggestions

- **Sent**: the episode's transcript in slices of about 15 min that overlap by about 1 min. It is split into sentences, each numbered, with its start timecode and the first name of who speaks (no first name with `mixed`). Film clip passages are marked. The instructions describe Julien's kinds of cuts (table above) and include his examples (part 6), most recent first, within a size limit.
- **Asked**: a list of passages, each with its first and last sentence (numbers), its kind (`spoken_cut_request`, `mistake`, `backchannel`, `false_start`, `spoiler`, `off_topic`, `repetition`, `other`), a confidence (`sure` or `maybe`) and a one-sentence reason. No maximum number: it depends on the episode (Julien, Dec 13, 2026). The instructions ask only for what Julien would likely cut, not everything debatable; the confidence is written in the edit file so that he starts with the surest ones. For the first slice, also: the number of the last sentence of the opening (the three statements), or nothing.
- **Checked**: numbers exist and are in order; passages outside film clips; duplicates from the overlapping zones merged.
- **Applied**: one `Suggestion` event (source `claude`) per passage, with the kind and the reason in the edit file, and a `Suggestion` marker in the MIDI file and in the mix's WAV, named by its type only like the others. Nothing is cut. The `Theme song` marker goes at the end of the opening sentence.
- **Fallback**: no suggestions, and the report says why. If Claude fails partway (for example on slice 5 of 8), the suggestions of the slices already received are kept and the report says which slices are missing; this holds for any question split into several calls.

### 5. Sound settings

Last in the plan, and **off by default** (`[claude] sound = false`) until Julien has validated M4's sound by ear. This part is only a sketch: it will get its own short design after the listening, because the filters themselves may change. Two points are already set: it runs at the sound stage (not in `analyze()`, so not with `--dry-run`), where the full-resolution measurements exist; and it requires replacing the free `[sound] filters` string with structured settings (band gains, compressor threshold) and `denoise_passes` with one value per voice.

- **Sent**: each voice track's measurements before processing (LUFS, true peak, noise floor, balance of the low / mid / high bands) and the current settings.
- **Asked**: for each voice, the number of DeepFilterNet passes (1 to 3) and an offset on the gains of the EQ bands of `[sound] filters` and on the compressor threshold, with a reason.
- **Checked**: each value brought back into a fixed range (gains ±3 dB, threshold ±4 dB); an answer out of range is clamped, not rejected.
- **Applied**: one filter chain per voice; the `### Sound` section gives the settings kept and why.
- **Fallback**: the configuration's settings.

### 6. Learning from edited episodes: `pedit learn`

```bash
pedit learn --raw <raw.wav> [--raw <voice 2.wav>] --edited <edit.wav>
```

- Transcribes the raw (each voice, or the stereo of both) and the edit (a single file), with the same Whisper and the same cache as `run`.
- Aligns the two word sequences (normalized words, sequence matching). Passages added in the edit (theme song, clips) are ignored. A removed passage becomes an example if it is at least 3 words or 1 s long, to leave out small transcription differences.
- Each example keeps: the removed text, the sentence before and after, the duration, the episode (name and fingerprint of the raw: file name, size, hash of the file's start) and the date.
- `run` never sends Claude the examples taken from the raw it is processing (same fingerprint): Claude does not see the answers, and the blind test on *The Night Before* works by itself.
- Writes to `platformdirs.user_data_dir("podcleaner-editor")/cut_examples.jsonl` (outside the repository); running again on the same episode replaces its examples. The examples stay local: they hold the episodes' words.
- Asks Claude nothing.

### 7. The edit file

- Claude's events have `source = "claude"`; the reason column says so.
- The report's `### Claude's opinions` section, which today says "None: processed without Claude.", is filled in:
  - the status line (used, not logged in, turned off, stopped after an error, and which);
  - per kind of question: calls, time, tokens;
  - the log of opinions: for each "euh" judged, overlap sorted, instruction recognized and suggestion, the timecode, the opinion and the reason.

## Decided with Julien

- The goal: find what should be fixed or removed, and place markers (Dec 13, 2026).
- The five uses stay in the milestone (Dec 13, 2026).
- Approach A: one call per kind of question, batched (Dec 13, 2026).
- The examples come from his edited episodes, transcribed and compared with the raw.
- The sound settings come last, after listening to M4.
- No maximum number of suggestions: it depends on the episode (Dec 13, 2026).

## My calls (to correct if needed)

- `pedit learn` is a separate command, run once per edited episode.
- The examples stay in the user's data folder, outside the repository.
- Slices of about 15 min with ~1 min of overlap.
- `Suggestion` and `Theme song` markers, named by their type only like the others.
- The opinions are cached: running again asks Claude nothing.
- The step also runs with `--dry-run`.
- The model stays the one in `[claude] model` (`claude-sonnet-5-5`).
- `[claude] sound = false` by default.
- An "euh" kept by Claude has no marker in Logic.
- Answers already received are kept when Claude fails partway through a question split into several calls.
- An episode's examples are recognized by its raw's fingerprint and never sent when processing that same raw.

## Left to the plan

- The exact text of the instructions to Claude and of the JSON schemas.
- The time limit per call, the size limit of the examples sent, which examples to pick when there are too many.
- The thresholds of the wider rule for spoken instructions.
- Splitting the transcript into sentences (Whisper's punctuation, pauses).

## Verification

- Fast tests: a fake runner plays the CLI (correct answer, error, time limit, unreadable JSON, out-of-range numbers) for each use, and checks the fallback and the stop after the first error.
- `pedit learn` tested on small made-up texts (removed passages, added passages, transcription differences).
- By hand, on *The Night Before*: run `run --dry-run` (its own examples are left out automatically), then compare the suggestions with Julien's real cuts. Count the cuts found and the suggestions with no cut, and Julien judges whether the list is useful. A second edited episode will be needed to test with examples.
- On the test recording `samples/pedit`: the 3 expected overlaps stay or are explained in the log; the 3 markers and the 6 "euh"s do not change without a written reason.
- Measure on *The Night Before* the number of calls, the time and the tokens, and write them in the roadmap.
