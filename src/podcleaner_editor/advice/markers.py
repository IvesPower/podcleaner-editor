"""Claude's opinion on passages that may be spoken instructions the rules did not catch."""

from collections.abc import Sequence

from podcleaner_editor.advice.answers import valid_items
from podcleaner_editor.advice.report import Opinion
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.detect.markers import MarkerCandidate
from podcleaner_editor.events import Event, EventType

KIND = "markers"

_TYPES = {"cut_request": EventType.CUT_REQUEST, "clip_to_add": EventType.CLIP_TO_ADD}

SYSTEM = (
    "In this French podcast, the hosts sometimes give spoken instructions to 'Claude' for the "
    "editor ('dis Claude, on va couper ce passage', 'Claude, ajoute l'extrait'). For each "
    "numbered passage (its words are numbered), say whether it is a cut request "
    "('cut_request'), a clip to add ('clip_to_add') or not an instruction ('none', for example "
    "a person named Claude). For an instruction, give the number of its first and last word. "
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
                    "decision": {"type": "string", "enum": [*_TYPES, "none"]},
                    "first_word": {"type": "integer"},
                    "last_word": {"type": "integer"},
                    "reason": {"type": "string"},
                },
                "required": ["number", "decision", "first_word", "last_word", "reason"],
            },
        }
    },
    "required": ["items"],
}


def _is_index(value: object, count: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= count


def review_candidates(
    candidates: Sequence[MarkerCandidate],
    words: dict[str, list[Word]],
    client: ClaudeClient,
) -> tuple[list[Event], list[Opinion]]:
    """The instructions Claude recognizes among the candidates, and its opinions."""
    asked: list[tuple[MarkerCandidate, list[Word]]] = []
    lines: list[str] = []
    for candidate in candidates:
        shown = words.get(candidate.track, [])[candidate.first : candidate.last + 1]
        if not shown:
            continue
        asked.append((candidate, shown))
        numbered = " ".join(f"{n}:{w.text.strip()}" for n, w in enumerate(shown, 1))
        lines.append(f"[{len(asked)}] ({candidate.track}) {numbered}")
    if not asked:
        return [], []
    answer = client.ask(KIND, SYSTEM, "\n".join(lines), SCHEMA)
    raw = (answer or {}).get("items")
    raw = raw if isinstance(raw, list) else []
    events: list[Event] = []
    opinions: list[Opinion] = []
    for number, decision, reason in valid_items(answer, len(asked), (*_TYPES, "none")):
        candidate, shown = asked[number - 1]
        span = (shown[0].start, shown[-1].end)
        if decision == "none":
            opinions.append(Opinion("marker", *span, candidate.track, decision, reason))
            continue
        item = next(
            i
            for i in raw
            if isinstance(i, dict) and type(i.get("number")) is int and i["number"] == number
        )
        first, last = item.get("first_word"), item.get("last_word")
        if not (_is_index(first, len(shown)) and _is_index(last, len(shown)) and first <= last):
            continue
        opinions.append(Opinion("marker", *span, candidate.track, decision, reason))
        events.append(
            Event(
                _TYPES[decision],
                shown[first - 1].start,
                shown[last - 1].end,
                candidate.track,
                f"Claude: {reason}",
                source="claude",
            )
        )
    return events, opinions
