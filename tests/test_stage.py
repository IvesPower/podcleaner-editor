import json
import subprocess
from pathlib import Path

from podcleaner_editor.advice import fillers as filler_advice
from podcleaner_editor.advice import markers as marker_advice
from podcleaner_editor.advice import overlaps as overlap_advice
from podcleaner_editor.advice import suggestions as suggestion_advice
from podcleaner_editor.advice.stage import advise
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.audio_io import AudioInfo
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.config import Settings
from podcleaner_editor.detect.fillers import Filler
from podcleaner_editor.detect.markers import MarkerCandidate
from podcleaner_editor.episode import Episode, Track
from podcleaner_editor.events import Event, EventType
from podcleaner_editor.timeline import Interval as I

KINDS = {
    filler_advice.SYSTEM: filler_advice.KIND,
    overlap_advice.SYSTEM: overlap_advice.KIND,
    marker_advice.SYSTEM: marker_advice.KIND,
    suggestion_advice.SYSTEM: suggestion_advice.KIND,
}

ANSWERS = {
    filler_advice.KIND: {"items": [{"number": 1, "decision": "keep", "reason": "rhythm"}]},
    overlap_advice.KIND: {
        "items": [{"number": 1, "decision": "backchannel", "reason": "just agrees"}]
    },
    marker_advice.KIND: {
        "items": [
            {
                "number": 1,
                "decision": "cut_request",
                "first_word": 1,
                "last_word": 3,
                "reason": "asks for a cut",
            }
        ]
    },
    suggestion_advice.KIND: {
        "passages": [
            {"first": 1, "last": 1, "kind": "mistake", "confidence": "sure", "reason": "wrong"}
        ],
        "opening_end": None,
    },
}


class KindRunner:
    """Answers each call by the kind of question, read from the system prompt."""

    def __init__(self, fail_first: bool = False):
        self.kinds: list[str] = []
        self.fail_first = fail_first

    def __call__(self, args, stdin, timeout):
        kind = KINDS[Path(args[args.index("--system-prompt-file") + 1]).read_text("utf-8")]
        self.kinds.append(kind)
        if self.fail_first and len(self.kinds) == 1:
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="boom")
        out = json.dumps({"structured_output": ANSWERS[kind], "usage": {}, "duration_ms": 5})
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")


def _track(label: str) -> Track:
    return Track(label, AudioInfo(Path(f"{label}.wav"), 60.0, 48000, 1, "pcm_s24le", "wav"))


SEPARATE = Episode("ep", (_track("Julien"), _track("Franck")), _track("Film"))
MIXED = Episode("ep", (_track("Julien + Franck"),), _track("Film"))

WORDS = [
    Word("alors", 1.0, 1.4),
    Word("euh", 1.5, 1.9),
    Word("bon.", 2.0, 2.4),
    Word("Cloud", 10.0, 10.3),
    Word("on", 10.3, 10.5),
    Word("coupe.", 10.5, 11.0),
]
FILLER = Filler(WORDS[1], "Julien", "alors [euh] bon", I(1.45, 1.95), "Isolated hesitation")
OVERLAP = Event(EventType.OVERLAP, 5.0, 5.5, "Franck", "Franck tries to speak")
FILM = Event(EventType.FILM_CLIP, 30.0, 40.0, "Film", "Activity on the film track")


def _advise(episode, runner, label="Julien"):
    words = {t.label: (WORDS if t.label == label else []) for t in episode.voices}
    fillers = [Filler(FILLER.word, label, FILLER.context, FILLER.cut, FILLER.reason)]
    events = [FILM, OVERLAP] if episode.layout == "separate" else [FILM]
    candidates = [MarkerCandidate(label, 3, 5)]
    client = ClaudeClient("claude", "m", runner=runner)
    return advise(
        episode, words, fillers, events, candidates, [I(30.0, 40.0)], [], client, Settings()
    )


def test_advise_runs_each_kind_once():
    runner = KindRunner()
    advice = _advise(SEPARATE, runner)
    assert runner.kinds == ["hesitations", "overlaps", "markers", "suggestions"]
    [filler] = advice.fillers
    assert filler.cut is None and filler.reason == "Kept by Claude: rhythm"
    types = [e.type for e in advice.events]
    assert EventType.OVERLAP not in types
    assert EventType.CUT_REQUEST in types and EventType.SUGGESTION in types
    report = advice.report
    assert report.status == "Used."
    assert set(report.usage) == {"hesitations", "overlaps", "markers", "suggestions"}
    assert [o.start for o in report.opinions] == sorted(o.start for o in report.opinions)
    assert {o.kind for o in report.opinions} == {"hesitation", "overlap", "marker", "suggestion"}
    assert report.missing == ()

    runner = KindRunner()
    _advise(MIXED, runner, label="Julien + Franck")
    assert runner.kinds == ["hesitations", "markers", "suggestions"]


def test_advise_stops_after_an_error():
    runner = KindRunner(fail_first=True)
    advice = _advise(SEPARATE, runner)
    assert runner.kinds == ["hesitations"]
    assert advice.report.status.startswith("Stopped after an error")
    [filler] = advice.fillers
    assert filler.cut == FILLER.cut
    assert advice.events == [FILM, OVERLAP]
    assert advice.report.opinions == ()
    assert advice.report.missing == (
        "hesitations",
        "overlaps",
        "markers",
        "suggestions, slice 1 of 1",
    )


def test_advise_lists_the_kinds_left_unasked_after_a_later_error():
    class FailSecond(KindRunner):
        def __call__(self, args, stdin, timeout):
            if len(self.kinds) == 1:
                self.kinds.append("failed")
                return subprocess.CompletedProcess(args, 1, stdout="", stderr="boom")
            return super().__call__(args, stdin, timeout)

    advice = _advise(SEPARATE, FailSecond())
    assert advice.report.missing == ("overlaps", "markers", "suggestions, slice 1 of 1")


def test_advise_with_claude_unavailable_asks_nothing():
    words = {"Julien": WORDS, "Franck": []}
    client = ClaudeClient(None, "m", status="Claude Code is not installed.")
    steps: list[str] = []
    advice = advise(
        SEPARATE, words, [FILLER], [OVERLAP], [], [], [], client, Settings(), progress=steps.append
    )
    assert steps == []
    assert advice.fillers == [FILLER] and advice.events == [OVERLAP]
    assert advice.report.status == "Claude Code is not installed."
    assert advice.report.missing == () and advice.report.usage == {}
