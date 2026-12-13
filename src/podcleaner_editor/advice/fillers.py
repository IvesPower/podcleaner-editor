"""Claude's opinion on the hesitations the rules would cut."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

from podcleaner_editor.advice.report import Opinion
from podcleaner_editor.advice.sentences import Sentence, split_sentences
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.detect.fillers import Filler

KIND = "hesitations"

SYSTEM = (
    "You are the editor of a French podcast. For each numbered hesitation (the 'euh' is in "
    "brackets), say whether cutting it keeps the sentence natural ('cut') or whether it "
    "carries meaning or rhythm ('keep'). Give one short reason each."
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
                    "decision": {"type": "string", "enum": ["cut", "keep"]},
                    "reason": {"type": "string"},
                },
                "required": ["number", "decision", "reason"],
            },
        }
    },
    "required": ["items"],
}


def _word_index(track_words: Sequence[Word], word: Word) -> int | None:
    for i, candidate in enumerate(track_words):
        if candidate is word:
            return i
    for i, candidate in enumerate(track_words):
        if candidate.start == word.start:
            return i
    return None


def _line(number: int, filler: Filler, words: dict[str, list[Word]], sentences: list[Sentence]):
    track_words = words.get(filler.track, [])
    index = _word_index(track_words, filler.word)
    if index is None:
        return None
    for s in sentences:
        if s.track == filler.track and s.first_word <= index <= s.last_word:
            shown = [
                f"[{w.text.strip()}]" if i == index else w.text.strip()
                for i, w in enumerate(track_words[s.first_word : s.last_word + 1], s.first_word)
            ]
            return f"[{number}] ({filler.track}) {' '.join(shown)}"
    return None


def judge_fillers(
    fillers: Sequence[Filler], words: dict[str, list[Word]], client: ClaudeClient
) -> tuple[list[Filler], list[Opinion]]:
    """The fillers, with those Claude wants to keep left in the audio, and its opinions."""
    result = list(fillers)
    sentences = split_sentences(words)
    asked: list[int] = []  # index in `result` of each numbered hesitation
    lines: list[str] = []
    for i, filler in enumerate(result):
        if filler.cut is None:
            continue
        line = _line(len(asked) + 1, filler, words, sentences)
        if line is not None:
            asked.append(i)
            lines.append(line)
    if not asked:
        return result, []
    answer = client.ask(KIND, SYSTEM, "\n".join(lines), SCHEMA)
    if answer is None:
        return result, []
    opinions: list[Opinion] = []
    items = answer.get("items")
    items = [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []
    # A number given twice is contradictory: neither answer is used.
    counts = Counter(i["number"] for i in items if isinstance(i.get("number"), int))
    for item in items:
        number, decision, reason = item.get("number"), item.get("decision"), item.get("reason")
        if (
            not isinstance(number, int)
            or isinstance(number, bool)
            or not 1 <= number <= len(asked)
            or counts[number] > 1
            or decision not in ("cut", "keep")
            or not isinstance(reason, str)
        ):
            continue
        filler = result[asked[number - 1]]
        if decision == "keep":
            result[asked[number - 1]] = replace(
                filler, cut=None, flagged=False, reason=f"Kept by Claude: {reason}"
            )
        opinions.append(
            Opinion(
                "hesitation", filler.word.start, filler.word.end, filler.track, decision, reason
            )
        )
    return result, opinions
