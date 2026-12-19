"""Claude's suggestions of passages to fix or remove, and the end of the opening sentence."""

from collections.abc import Sequence

from podcleaner_editor.advice.examples import CutExample
from podcleaner_editor.advice.report import Opinion
from podcleaner_editor.advice.sentences import Sentence, render_numbered
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.events import Event, EventType
from podcleaner_editor.timeline import Interval

KIND = "suggestions"

SUGGESTION_KINDS = (
    "spoken_cut_request",
    "mistake",
    "backchannel",
    "false_start",
    "spoiler",
    "off_topic",
    "repetition",
    "other",
)
CONFIDENCES = ("sure", "maybe")

_THEME_REASON = "End of the opening sentence"

SYSTEM = """\
You are the editor of a French podcast about films, with two hosts. Julien edits each episode \
by hand. You read the transcript and point him to the passages he would likely remove: you \
only place markers, Julien listens and decides.

The show's format: each episode opens with one sentence made of three statements, then the \
theme song plays. Film clips are inserted during editing; a sentence marked "(film clip \
playing)" overlaps a clip.

The kinds of cuts Julien makes, with a real example of each from his edits:
- spoken_cut_request: a cut asked for in passing, without "dis Claude"; he removes the request \
and what it refers to. Example: "non on va l'effacer ça", "ah bah fallait pas le dire ça, tu \
le couperas".
- mistake: a mistake then its correction; only the right version stays. Example: "Pour moi Sex \
Friends c'est le film avec Vince Vaughn et Jennifer Aniston. Ah non c'est La Rupture ça pardon. \
Ah non c'est Ashton Kutcher. Une chance sur deux."
- backchannel: a short agreement of the other host that adds nothing. Example: "ouais ouais \
et", "oui bah oui", "oh oui oui clairement".
- false_start: a false start or an abandoned sentence fragment. Example: "parce que… Alors,", \
"et du coup elle lui dit casse-toi".
- spoiler: information not to give the listeners. Example: "on arrive bientôt à la fin de la \
saison, il nous reste un épisode".
- off_topic: a small digression away from the subject. Example: part of an aside on the Switch \
2 updates.
- repetition: a film line a host says again where the clip itself is inserted (not ordinary \
repetition in conversation). Example: \
"félicitations vous allez passer la meilleure soirée de votre vie…".
- other: anything else Julien would clearly remove; the reason says why.

Rules:
- Flag only what Julien would likely cut, not everything debatable. The conversation stays \
natural: jokes, opinions and lively tangents stay. When in doubt, leave it out. There is no \
quota: some slices have nothing to flag, and each passage you flag must be worth his time.
- A lone hesitation ("euh") is handled elsewhere: do not flag it alone.
- Never flag a sentence marked "(film clip playing)".
- Confidence: "sure" when Julien would almost certainly cut it, "maybe" otherwise.
- Julien's earlier cuts, when given, show his taste: follow them.

How to answer:
- passages: each passage is a run of consecutive sentences; give the number of its first and \
last sentence (first <= last, only numbers shown in this slice), keeping it to what should go; \
its kind; its confidence; and one short sentence in English as the reason.
- opening_end: only in the slice that starts the episode, the number of the last sentence of \
the opening (the sentence of three statements before the theme song), or null if there is \
none. In every other slice, opening_end is null.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "passages": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "first": {"type": "integer"},
                    "last": {"type": "integer"},
                    "kind": {"type": "string", "enum": list(SUGGESTION_KINDS)},
                    "confidence": {"type": "string", "enum": list(CONFIDENCES)},
                    "reason": {"type": "string"},
                },
                "required": ["first", "last", "kind", "confidence", "reason"],
            },
        },
        "opening_end": {"type": ["integer", "null"]},
    },
    "required": ["passages", "opening_end"],
}

_NO_EXAMPLE = "No example of Julien's cuts from earlier episodes yet: rely on the kinds above."


def slices(
    sentences: Sequence[Sentence], *, length_s: float = 900.0, overlap_s: float = 60.0
) -> list[list[Sentence]]:
    """Slices of `length_s`, each starting `length_s - overlap_s` after the previous one.

    A sentence belongs to each slice it starts in; empty slices are left out.
    """
    if not sentences:
        return []
    step = length_s - overlap_s
    origin = min(s.start for s in sentences)
    last_start = max(s.start for s in sentences)
    found: list[list[Sentence]] = []
    begin = origin
    while True:
        part = [s for s in sentences if begin <= s.start < begin + length_s]
        if part:
            found.append(part)
        if begin + length_s > last_start:
            return found
        begin += step


def examples_text(
    examples: Sequence[CutExample], *, max_count: int = 60, max_chars: int = 30_000
) -> str:
    """Julien's earlier cuts in their order (most recent first), within the limits."""
    header = (
        "Passages Julien removed from earlier episodes, most recent first "
        "(the removed words are between [[ and ]]):"
    )
    lines = [header]
    size = len(header)
    for example in examples[:max_count]:
        line = (
            f"- …{example.before} [[{example.text}]] {example.after}… ({example.duration_s:.1f} s)"
        )
        if size + 1 + len(line) > max_chars:
            break
        lines.append(line)
        size += 1 + len(line)
    return "\n".join(lines) if len(lines) > 1 else _NO_EXAMPLE


def _is_int(value: object) -> bool:
    return type(value) is int


def _passages(answer: dict, by_number: dict[int, Sentence]) -> list[tuple[int, int, str, str, str]]:
    """The well-formed (first, last, kind, confidence, reason) of an answer, in answer order."""
    raw = answer.get("passages")
    found = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            continue
        first, last = item.get("first"), item.get("last")
        kind, confidence, reason = item.get("kind"), item.get("confidence"), item.get("reason")
        if (
            _is_int(first)
            and _is_int(last)
            and first in by_number
            and last in by_number
            and first <= last
            and kind in SUGGESTION_KINDS
            and confidence in CONFIDENCES
            and isinstance(reason, str)
        ):
            found.append((first, last, kind, confidence, reason))
    return found


def _prompt(
    part: Sequence[Sentence],
    index: int,
    count: int,
    *,
    examples: str,
    film: Sequence[Interval],
    speakers: bool,
) -> str:
    """The examples, then the numbered slice; only the first slice asks for opening_end."""
    if index == 1:
        opening = (
            "This slice starts the episode: give opening_end, the number of the last sentence "
            "of the opening, or null if there is none."
        )
    else:
        opening = "This slice does not start the episode: opening_end must be null."
    numbered = render_numbered(part, speakers=speakers, film=film)
    return f"{examples}\n\nSlice {index} of {count}. {opening}\n\n{numbered}"


def suggest_cuts(
    sentences: Sequence[Sentence],
    film: Sequence[Interval],
    examples: Sequence[CutExample],
    client: ClaudeClient,
    *,
    speakers: bool,
) -> tuple[list[Event], list[Opinion], list[str]]:
    """Claude's suggestions, at most one theme song marker, the opinions and the missing slices."""
    parts = slices(sentences)
    if not parts:
        return [], [], []
    shown = examples_text(examples)
    events: list[Event] = []
    opinions: list[Opinion] = []
    missing: list[str] = []
    kept: list[tuple[int, int]] = []
    for index, part in enumerate(parts, start=1):
        prompt = _prompt(part, index, len(parts), examples=shown, film=film, speakers=speakers)
        answer = client.ask(KIND, SYSTEM, prompt, SCHEMA)
        if answer is None:
            missing.append(f"{KIND}, slice {index} of {len(parts)}")
            continue
        by_number = {s.number: s for s in part}
        for first, last, kind, confidence, reason in _passages(answer, by_number):
            if any(first <= b and a <= last for a, b in kept):
                continue
            span = [s for s in part if first <= s.number <= last]
            start, end = by_number[first].start, max(s.end for s in span)
            if any(start < c.end and c.start < end for c in film):
                continue
            kept.append((first, last))
            track = by_number[first].track
            answer_text = f"{kind}, {confidence}"
            opinions.append(Opinion("suggestion", start, end, track, answer_text, reason))
            events.append(
                Event(
                    EventType.SUGGESTION,
                    start,
                    end,
                    track,
                    f"Claude ({answer_text}): {reason}",
                    source="claude",
                )
            )
        opening_end = answer.get("opening_end")
        if index == 1 and _is_int(opening_end) and opening_end in by_number:
            s = by_number[opening_end]
            opinions.insert(
                0, Opinion("theme", s.end, s.end, s.track, "opening end", _THEME_REASON)
            )
            events.insert(
                0,
                Event(
                    EventType.THEME_SONG,
                    s.end,
                    s.end,
                    s.track,
                    f"Claude: {_THEME_REASON}",
                    source="claude",
                ),
            )
    return events, opinions, missing
