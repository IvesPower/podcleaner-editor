"""The transcript cut into numbered sentences, as Claude reads it."""

from collections.abc import Sequence
from dataclasses import dataclass

from podcleaner_editor.analysis.words import Word
from podcleaner_editor.timeline import Interval

_SENTENCE_END = (".", "?", "!", "…")


@dataclass(frozen=True)
class Sentence:
    """A run of words of one track; word indexes refer to that track's words."""

    number: int
    track: str
    start: float
    end: float
    text: str
    first_word: int
    last_word: int


def _split_track(track: str, words: Sequence[Word], pause_s: float, max_s: float) -> list[Sentence]:
    sentences: list[Sentence] = []
    first = 0
    for i, word in enumerate(words):
        last = i == len(words) - 1
        ends = word.text.strip().endswith(_SENTENCE_END)
        pause = not last and words[i + 1].start - word.end > pause_s
        too_long = not last and words[i + 1].end - words[first].start > max_s
        if last or ends or pause or too_long:
            text = " ".join(w.text.strip() for w in words[first : i + 1])
            sentences.append(Sentence(0, track, words[first].start, word.end, text, first, i))
            first = i + 1
    return sentences


def split_sentences(
    words: dict[str, list[Word]], *, pause_s: float = 0.7, max_s: float = 30.0
) -> list[Sentence]:
    """Sentences of every track, sorted by start and numbered from 1."""
    found = [s for track, ws in words.items() for s in _split_track(track, ws, pause_s, max_s)]
    found.sort(key=lambda s: (s.start, s.track))
    return [
        Sentence(n, s.track, s.start, s.end, s.text, s.first_word, s.last_word)
        for n, s in enumerate(found, start=1)
    ]


def _minutes_seconds(seconds: float) -> str:
    """`MM:SS.s`; minutes keep counting past 59."""
    tenths = round(seconds * 10)
    minutes, rest = divmod(tenths, 600)
    return f"{minutes:02d}:{rest // 10:02d}.{rest % 10}"


def render_numbered(
    sentences: Sequence[Sentence], *, speakers: bool, film: Sequence[Interval] = ()
) -> str:
    """One line per sentence: `[12] 03:21.4 Julien: text`."""
    lines = []
    for s in sentences:
        who = f"{s.track}: " if speakers else ""
        line = f"[{s.number}] {_minutes_seconds(s.start)} {who}{s.text}"
        if any(s.start < c.end and c.start < s.end for c in film):
            line += " (film clip playing)"
        lines.append(line)
    return "\n".join(lines)
