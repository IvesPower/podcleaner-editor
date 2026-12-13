import json
import subprocess

from podcleaner_editor.advice.markers import review_candidates
from podcleaner_editor.advice.report import Opinion
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.detect.markers import MarkerCandidate
from podcleaner_editor.events import Event, EventType

WORDS = {
    "Julien": [
        Word("alors", 0.0, 0.4),
        Word("Claude", 0.5, 0.9),
        Word("on", 1.0, 1.1),
        Word("va", 1.1, 1.3),
        Word("couper", 1.3, 1.7),
        Word("ce", 1.7, 1.8),
        Word("passage.", 1.8, 2.3),
    ]
}
CANDIDATE = MarkerCandidate("Julien", 0, 6)


class Runner:
    def __init__(self, answer):
        self.answer = answer
        self.calls = []

    def __call__(self, args, stdin, timeout):
        self.calls.append(stdin)
        out = json.dumps({"structured_output": self.answer, "usage": {}, "duration_ms": 1})
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")


def _review(answer, candidates=(CANDIDATE,)):
    runner = Runner(answer)
    result = review_candidates(list(candidates), WORDS, ClaudeClient("claude", "m", runner=runner))
    return runner, *result


def _item(decision, first=2, last=7, number=1):
    return {
        "number": number,
        "decision": decision,
        "first_word": first,
        "last_word": last,
        "reason": "why",
    }


def test_words_are_numbered_in_the_text_sent():
    runner, _, _ = _review({"items": []})
    assert "[1] (Julien) 1:alors 2:Claude 3:on 4:va 5:couper 6:ce 7:passage." in runner.calls[0]


def test_candidate_becomes_a_marker():
    _, events, opinions = _review({"items": [_item("cut_request")]})
    assert events == [
        Event(EventType.CUT_REQUEST, 0.5, 2.3, "Julien", "Claude: why", source="claude")
    ]
    assert opinions == [Opinion("marker", 0.0, 2.3, "Julien", "cut_request", "why")]


def test_clip_to_add_and_none():
    _, events, _ = _review({"items": [_item("clip_to_add", 1, 3)]})
    assert [(e.type, e.start, e.end) for e in events] == [(EventType.CLIP_TO_ADD, 0.0, 1.1)]
    _, events, opinions = _review({"items": [_item("none")]})
    assert events == []
    assert [o.answer for o in opinions] == ["none"]


def test_word_numbers_outside_the_candidate_are_ignored():
    for first, last in [(0, 7), (2, 8), (5, 3), ("2", 7), (True, 7), (None, 7)]:
        _, events, opinions = _review({"items": [_item("cut_request", first, last)]})
        assert events == [] and opinions == []


def test_no_candidate_asks_nothing():
    runner = Runner({"items": []})
    assert review_candidates([], WORDS, ClaudeClient("claude", "m", runner=runner)) == ([], [])
    assert runner.calls == []


def test_no_answer_gives_nothing():
    _, events, opinions = _review(None)
    assert events == [] and opinions == []


def test_none_needs_no_word_numbers():
    item = {"number": 1, "decision": "none", "reason": "a first name"}
    _, events, opinions = _review({"items": [item]})
    assert events == []
    assert opinions == [Opinion("marker", 0.0, 2.3, "Julien", "none", "a first name")]


def test_malformed_answers_never_crash():
    good = _item("cut_request", 2, 7, number=2)
    c2 = MarkerCandidate("Julien", 0, 6)
    bad_items = [
        {"decision": "cut_request", "first_word": 1, "last_word": 2, "reason": "x"},
        {**_item("cut_request"), "number": [1]},
        "text",
        None,
        {**_item("cut_request"), "number": 1},
        {**_item("none"), "number": 1},
    ]
    for answer in [{"items": None}, {"items": "x"}, {"items": bad_items + [good]}]:
        _, events, opinions = _review(answer, (CANDIDATE, c2))
        assert len(events) == len(opinions) == (1 if answer["items"] == bad_items + [good] else 0)


def test_items_are_matched_on_integer_numbers_only():
    fake = {**_item("cut_request", 1, 1), "number": 1.0}
    _, events, _ = _review({"items": [fake, _item("cut_request", 2, 7)]})
    assert [(e.start, e.end) for e in events] == [(0.5, 2.3)]
