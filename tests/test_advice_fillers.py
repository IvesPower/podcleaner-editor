import json
import subprocess

from podcleaner_editor.advice.fillers import judge_fillers
from podcleaner_editor.advice.report import Opinion
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.detect.fillers import Filler
from podcleaner_editor.timeline import Interval as I

WORDS = {
    "Julien": [
        Word("alors", 0.0, 0.4),
        Word("euh", 0.5, 0.8),
        Word("on", 0.9, 1.0),
        Word("parle.", 1.0, 1.4),
        Word("Donc", 5.0, 5.3),
        Word("euh", 5.4, 5.7),
        Word("voilà.", 5.8, 6.2),
    ],
    "Franck": [
        Word("oui", 2.0, 2.3),
        Word("euh", 2.4, 2.7),
        Word("bien", 2.8, 3.0),
        Word("sûr.", 3.0, 3.3),
    ],
}


class Runner:
    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def __call__(self, args, stdin, timeout):
        self.calls.append(stdin)
        out = json.dumps({"structured_output": self.answer, "usage": {}, "duration_ms": 1})
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")


def _filler(track: str, index: int, cut: I | None) -> Filler:
    word = WORDS[track][index]
    return Filler(word, track, "ctx", cut, "Isolated hesitation" if cut else "Rule flag")


def _three() -> list[Filler]:
    return [
        _filler("Julien", 1, I(0.5, 0.8)),
        _filler("Franck", 1, None),
        _filler("Julien", 5, I(5.4, 5.7)),
    ]


def test_only_cut_fillers_are_sent():
    runner = Runner({"items": []})
    judge_fillers(_three(), WORDS, ClaudeClient("claude", "m", runner=runner))
    text = runner.calls[0]
    assert "[1] (Julien) alors [euh] on parle." in text
    assert "[2] (Julien) Donc [euh] voilà." in text
    assert "oui" not in text


def test_keep_leaves_the_filler_in_the_audio():
    answer = {
        "items": [
            {"number": 1, "decision": "keep", "reason": "Breaks the rhythm"},
            {"number": 2, "decision": "cut", "reason": "Isolated"},
        ]
    }
    fillers = _three()
    out, opinions = judge_fillers(
        fillers, WORDS, ClaudeClient("claude", "m", runner=Runner(answer))
    )
    assert out[0].cut is None
    assert out[0].flagged is False
    assert out[0].reason == "Kept by Claude: Breaks the rhythm"
    assert out[1] == fillers[1]
    assert out[2] == fillers[2]
    assert opinions == [
        Opinion("hesitation", 0.5, 0.8, "Julien", "keep", "Breaks the rhythm"),
        Opinion("hesitation", 5.4, 5.7, "Julien", "cut", "Isolated"),
    ]


def test_invalid_items_are_ignored():
    answer = {
        "items": [
            {"number": 7, "decision": "keep", "reason": "x"},
            {"number": 1, "decision": "keep", "reason": "first"},
            {"number": 1, "decision": "cut", "reason": "again"},
            {"number": 2, "decision": "maybe", "reason": "y"},
        ]
    }
    fillers = _three()
    out, opinions = judge_fillers(
        fillers, WORDS, ClaudeClient("claude", "m", runner=Runner(answer))
    )
    assert out == fillers
    assert opinions == []


def test_no_answer_keeps_the_rule():
    client = ClaudeClient(None, "m")
    fillers = _three()
    assert judge_fillers(fillers, WORDS, client) == (fillers, [])


def test_nothing_to_judge_asks_nothing():
    runner = Runner({"items": []})
    fillers = [_filler("Franck", 1, None)]
    out, opinions = judge_fillers(fillers, WORDS, ClaudeClient("claude", "m", runner=runner))
    assert (out, opinions) == (fillers, [])
    assert runner.calls == []
