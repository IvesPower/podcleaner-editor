import json
import subprocess

from podcleaner_editor.advice.overlaps import sort_overlaps
from podcleaner_editor.advice.report import Opinion
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.events import Event, EventType

WORDS = {
    "Julien": [
        Word("Alors", 10.0, 10.3),
        Word("on", 10.4, 10.5),
        Word("parle", 10.6, 11.0),
        Word("de", 11.1, 11.2),
        Word("ça.", 11.3, 12.0),
    ],
    "Franck": [
        Word("ouais", 10.8, 11.1),
        Word("mais", 20.0, 20.3),
        Word("non.", 20.4, 20.8),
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


def _client(answer) -> tuple[ClaudeClient, Runner]:
    runner = Runner(answer)
    return ClaudeClient("claude", "m", runner=runner), runner


OVERLAP = Event(EventType.OVERLAP, 10.8, 11.1, "Franck", "Franck tried to speak")
OTHER = Event(EventType.FILM_CLIP, 30.0, 35.0, "Film", "clip")


def test_overlap_text():
    client, runner = _client({"items": []})
    sort_overlaps([OVERLAP], WORDS, client)
    text = runner.calls[0]
    assert "[1]" in text
    assert "Franck" in text
    assert "ouais" in text
    assert "Alors on parle de ça." in text
    assert "mais non." not in text


def test_backchannel_is_removed():
    answer = {"items": [{"number": 1, "decision": "backchannel", "reason": "Just 'ouais'"}]}
    client, _ = _client(answer)
    events, opinions = sort_overlaps([OVERLAP], WORDS, client)
    assert events == []
    assert opinions == [Opinion("overlap", 10.8, 11.1, "Franck", "backchannel", "Just 'ouais'")]


def test_attempt_stays():
    answer = {"items": [{"number": 1, "decision": "attempt", "reason": "Takes the floor"}]}
    client, _ = _client(answer)
    events, opinions = sort_overlaps([OVERLAP], WORDS, client)
    assert events == [OVERLAP]
    assert opinions == [Opinion("overlap", 10.8, 11.1, "Franck", "attempt", "Takes the floor")]


def test_other_events_untouched():
    answer = {"items": [{"number": 1, "decision": "backchannel", "reason": "r"}]}
    client, _ = _client(answer)
    events, _ = sort_overlaps([OTHER, OVERLAP], WORDS, client)
    assert events == [OTHER]


def test_invalid_items_are_ignored():
    answer = {
        "items": [
            {"number": 4, "decision": "backchannel", "reason": "x"},
            {"number": 1, "decision": "backchannel", "reason": "a"},
            {"number": 1, "decision": "attempt", "reason": "b"},
        ]
    }
    client, _ = _client(answer)
    events, opinions = sort_overlaps([OVERLAP], WORDS, client)
    assert events == [OVERLAP]
    assert opinions == []


def test_no_overlap_asks_nothing():
    client, runner = _client({"items": []})
    assert sort_overlaps([OTHER], WORDS, client) == ([OTHER], [])
    assert runner.calls == []


def test_no_answer_keeps_every_overlap():
    client = ClaudeClient(None, "m")
    assert sort_overlaps([OTHER, OVERLAP], WORDS, client) == ([OTHER, OVERLAP], [])
