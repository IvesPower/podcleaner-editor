"""The Claude step of the analysis: each kind of question in turn, until Claude stops."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from podcleaner_editor.advice import suggestions
from podcleaner_editor.advice.examples import CutExample
from podcleaner_editor.advice.fillers import judge_fillers
from podcleaner_editor.advice.markers import review_candidates
from podcleaner_editor.advice.overlaps import sort_overlaps
from podcleaner_editor.advice.report import ClaudeReport, Opinion
from podcleaner_editor.advice.sentences import split_sentences
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.config import Settings
from podcleaner_editor.detect.fillers import Filler
from podcleaner_editor.detect.markers import MarkerCandidate
from podcleaner_editor.episode import Episode
from podcleaner_editor.events import Event, EventType
from podcleaner_editor.timeline import Interval


@dataclass(frozen=True)
class Advice:
    """The fillers and events once Claude has given its opinion, and the report of it."""

    fillers: list[Filler]
    events: list[Event]
    report: ClaudeReport


def advise(
    episode: Episode,
    words: dict[str, list[Word]],
    fillers: list[Filler],
    events: list[Event],
    candidates: Sequence[MarkerCandidate],
    film: Sequence[Interval],
    examples: Sequence[CutExample],
    client: ClaudeClient,
    settings: Settings,
    progress: Callable[[str], None] = lambda _: None,
) -> Advice:
    """Asks Claude about the hesitations, the overlaps (separate tracks only), the possible
    spoken markers, then for suggestions; a kind is skipped once Claude stopped answering.

    `settings` is not read yet: it keeps the step's signature in line with the other steps.
    """
    available_at_start = client.available
    fillers, events = list(fillers), list(events)
    opinions: list[Opinion] = []
    missing: list[str] = []

    # A kind with something to ask counts as missing when Claude stopped before or during it.
    if client.available:
        progress("Asking Claude about the hesitations…")
        fillers, found = judge_fillers(fillers, words, client)
        opinions += found
    if available_at_start and not client.available and any(f.cut is not None for f in fillers):
        missing.append("hesitations")
    separate = episode.layout == "separate"
    if client.available and separate:
        progress("Asking Claude about the overlaps…")
        events, found = sort_overlaps(events, words, client)
        opinions += found
    if available_at_start and not client.available and separate:
        if any(e.type is EventType.OVERLAP for e in events):
            missing.append("overlaps")
    if client.available:
        progress("Asking Claude about possible spoken markers…")
        added, found = review_candidates(candidates, words, client)
        events += added
        opinions += found
    if available_at_start and not client.available and candidates:
        missing.append("markers")
    sentences = split_sentences(words)
    if client.available:
        progress("Asking Claude for suggestions…")
        added, found, slices = suggestions.suggest_cuts(
            sentences, film, examples, client, speakers=episode.layout == "separate"
        )
        events += added
        opinions += found
        missing += slices
    elif available_at_start:
        # Claude stopped before the suggestions: every slice goes without an answer.
        parts = suggestions.slices(sentences)
        missing += [
            f"{suggestions.KIND}, slice {i} of {len(parts)}" for i in range(1, len(parts) + 1)
        ]

    report = ClaudeReport(
        client.status,
        dict(client.usage),
        tuple(sorted(opinions, key=lambda o: (o.start, o.end))),
        tuple(missing),
    )
    return Advice(fillers, events, report)
