"""Claude's opinion on the overlaps: real attempts to speak, or backchannels."""

from collections.abc import Sequence

from podcleaner_editor.advice.answers import valid_items
from podcleaner_editor.advice.report import Opinion
from podcleaner_editor.advice.sentences import Sentence, split_sentences
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.events import Event, EventType

KIND = "overlaps"

SYSTEM = (
    "You are the editor of a French podcast. In each numbered case, someone tries to speak "
    "while the other person holds the floor. Answer 'attempt' when they really try to take the "
    "floor, 'backchannel' for a backchannel, an agreement ('oui', 'mmh', 'ouais') or a laugh. "
    "Give one short reason each, in English."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "number": {"type": "integer"},
                    "decision": {"type": "string", "enum": ["attempt", "backchannel"]},
                    "reason": {"type": "string"},
                },
                "required": ["number", "decision", "reason"],
            },
        }
    },
    "required": ["items"],
}


def _text(number: int, event: Event, words: dict[str, list[Word]], sentences: list[Sentence]):
    spoken = " ".join(
        w.text.strip()
        for w in words.get(event.track, [])
        if w.start < event.end and event.start < w.end
    )
    holder = next(
        (s.text for s in sentences if s.track != event.track and s.start <= event.start <= s.end),
        "(no sentence)",
    )
    return (
        f"[{number}] {event.track} tries to speak at {event.start:.1f}-{event.end:.1f} s: "
        f"{spoken or '(nothing transcribed)'}\n    The other person was saying: {holder}"
    )


def sort_overlaps(
    events: Sequence[Event], words: dict[str, list[Word]], client: ClaudeClient
) -> tuple[list[Event], list[Opinion]]:
    """The events without the backchannels Claude sets aside, and its opinions."""
    sentences = split_sentences(words)
    asked = [e for e in events if e.type is EventType.OVERLAP]
    if not asked:
        return list(events), []
    text = "\n".join(_text(n, e, words, sentences) for n, e in enumerate(asked, start=1))
    answer = client.ask(KIND, SYSTEM, text, SCHEMA)
    opinions: list[Opinion] = []
    dropped: set[int] = set()
    for number, decision, reason in valid_items(answer, len(asked), ("attempt", "backchannel")):
        event = asked[number - 1]
        if decision == "backchannel":
            dropped.add(id(event))
        opinions.append(Opinion("overlap", event.start, event.end, event.track, decision, reason))
    return [e for e in events if id(e) not in dropped], opinions
