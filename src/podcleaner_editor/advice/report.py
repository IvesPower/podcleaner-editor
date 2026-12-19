"""What Claude was asked, what it answered and what it cost, for the editing file."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Opinion:
    """One answer of Claude about a moment of the episode."""

    kind: str  # "hesitation", "overlap", "marker", "suggestion" or "theme"
    start: float
    end: float
    track: str
    answer: str
    reason: str


@dataclass(frozen=True)
class Usage:
    """Calls made to Claude for one kind of question, and what they consumed."""

    calls: int = 0
    cached: int = 0
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.calls + other.calls,
            self.cached + other.cached,
            self.seconds + other.seconds,
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
        )


@dataclass(frozen=True)
class ClaudeReport:
    """The Claude layer of a run: its status, its consumption and its opinions."""

    status: str
    usage: dict[str, Usage]
    opinions: tuple[Opinion, ...]
    missing: tuple[str, ...]  # what got no answer, e.g. "suggestions, slice 5 of 8"
