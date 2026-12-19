import json
import subprocess

from podcleaner_editor.advice.examples import CutExample
from podcleaner_editor.advice.report import Opinion
from podcleaner_editor.advice.sentences import Sentence
from podcleaner_editor.advice.suggestions import examples_text, slices, suggest_cuts
from podcleaner_editor.claude_cli import ClaudeClient
from podcleaner_editor.events import Event, EventType
from podcleaner_editor.timeline import Interval


class Runner:
    """Answers each call with the next answer; `None` makes that call fail."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, args, stdin, timeout):
        self.calls.append(stdin)
        answer = self.answers[min(len(self.calls), len(self.answers)) - 1]
        if answer is None:
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="boom")
        out = json.dumps({"structured_output": answer, "usage": {}, "duration_ms": 1})
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")


def _sentences(count, step=10.0):
    """Sentence n starts at (n - 1) * step and lasts 4 s, alternating tracks."""
    return [
        Sentence(
            n, "Julien" if n % 2 else "Franck", (n - 1) * step, (n - 1) * step + 4, f"s{n}", 0, 0
        )
        for n in range(1, count + 1)
    ]


def _passage(first, last, kind="mistake", confidence="sure", reason="why"):
    return {"first": first, "last": last, "kind": kind, "confidence": confidence, "reason": reason}


def _suggest(sentences, *answers, film=(), examples=(), speakers=True):
    runner = Runner(*answers)
    client = ClaudeClient("claude", "m", runner=runner)
    result = suggest_cuts(sentences, list(film), list(examples), client, speakers=speakers)
    return runner, *result


EPISODE = _sentences(180)  # every 10 s over 30 min: three slices


def test_slices_overlap():
    found = slices(EPISODE)
    assert len(found) == 3
    assert found[1][0].start == 840.0
    assert {s.number for part in found for s in part} == set(range(1, 181))
    assert found[0][-1].start < 900.0 and found[1][-1].start < 840.0 + 900.0


def test_suggestion_event():
    answer = {
        "passages": [_passage(3, 5, reason="Wrong actor, corrected right after")],
        "opening_end": 2,
    }
    _, events, opinions, missing = _suggest(_sentences(10), answer)
    s = _sentences(10)
    assert events == [
        Event(EventType.THEME_SONG, s[1].end, s[1].end, s[1].track,
              "Claude: End of the opening sentence", source="claude"),
        Event(EventType.SUGGESTION, s[2].start, s[4].end, s[2].track,
              "Claude (mistake, sure): Wrong actor, corrected right after", source="claude"),
    ]  # fmt: skip
    assert opinions == [
        Opinion("theme", s[1].end, s[1].end, s[1].track, "opening end",
                "End of the opening sentence"),
        Opinion("suggestion", s[2].start, s[4].end, s[2].track, "mistake, sure",
                "Wrong actor, corrected right after"),
    ]  # fmt: skip
    assert missing == []


def test_opening_end_only_from_the_first_slice():
    first = {"passages": [], "opening_end": None}
    later = {"passages": [], "opening_end": 100}
    runner, events, opinions, _ = _suggest(EPISODE, first, later, later)
    assert events == [] and opinions == []
    assert "opening_end" in runner.calls[0]
    assert "opening_end must be null" in runner.calls[1]
    assert "opening_end must be null" not in runner.calls[0]


def test_invalid_passages_are_ignored():
    bad = [
        _passage(91, 92),  # exists, but outside the first slice
        _passage(0, 2),
        _passage(5, 3),
        _passage(3, 5, kind="boring"),
        _passage(3, 5, confidence="certain"),
        _passage(3, 5, reason=None),
        _passage(True, 5),
        _passage("3", 5),
        _passage(3.0, 5),
        {"first": 3},
        None,
        "passage",
    ]
    for answer in [
        {"passages": bad, "opening_end": True},
        {"passages": None, "opening_end": "2"},
        {"opening_end": 500},
        {"passages": "x"},
    ]:
        _, events, opinions, missing = _suggest(_sentences(90), answer)
        assert events == [] and opinions == [] and missing == []
    _, events, _, _ = _suggest(_sentences(90), {"passages": [*bad, _passage(3, 5)]})
    assert [(e.start, e.end) for e in events] == [(20.0, 44.0)]


def test_passages_on_film_clips_are_dropped():
    answer = {"passages": [_passage(3, 5), _passage(8, 9)], "opening_end": None}
    film = [Interval(41.0, 50.0)]  # touches sentence 5 (40-44 s)
    runner, events, opinions, _ = _suggest(_sentences(10), answer, film=film)
    assert [(e.start, e.end) for e in events] == [(70.0, 84.0)]
    assert len(opinions) == 1
    assert "(film clip playing)" in runner.calls[0]


def test_overlapping_slices_are_merged():
    first = {"passages": [_passage(86, 88, reason="first")], "opening_end": None}
    second = {"passages": [_passage(87, 89, kind="spoiler", reason="second")], "opening_end": None}
    third = {"passages": [], "opening_end": None}
    _, events, opinions, _ = _suggest(EPISODE, first, second, third)
    assert [(e.start, e.end, e.reason) for e in events] == [
        (850.0, 874.0, "Claude (mistake, sure): first")
    ]
    assert len(opinions) == 1


def test_failure_keeps_earlier_slices():
    first = {"passages": [_passage(3, 5)], "opening_end": None}
    second = {"passages": [_passage(100, 101)], "opening_end": None}
    runner, events, _, missing = _suggest(EPISODE, first, second, None)
    assert [(e.start, e.end) for e in events] == [(20.0, 44.0), (990.0, 1004.0)]
    assert missing == ["suggestions, slice 3 of 3"]
    assert len(runner.calls) == 3

    runner, events, _, missing = _suggest(_sentences(300), first, None)
    assert len(events) == 1
    assert missing == [f"suggestions, slice {i} of 4" for i in (2, 3, 4)]
    assert len(runner.calls) == 2


def _example(i):
    return CutExample(
        "ep", f"fp{i}", f"cut {i} " + "x" * 600, "before", "after", 2.0, f"2026-{i:03d}"
    )


def test_examples_text_limits():
    examples = [_example(i) for i in range(100)]
    text = examples_text(examples)
    assert len(text) <= 30_000
    assert text.count("cut ") <= 60
    assert text.index("cut 0 ") < text.index("cut 1 ")
    short = examples_text(examples[:3], max_count=2)
    assert "cut 1 " in short and "cut 2 " not in short
    assert "cut" in examples_text([]).lower() and "no " in examples_text([]).lower()
    few = [CutExample("ep", "fp", f"cut {i}", "b", "a", 1.0, "d") for i in range(100)]
    assert examples_text(few).count("cut ") == 60


def test_prompt_holds_examples_and_numbered_slice():
    runner, *_ = _suggest(
        _sentences(3), {"passages": [], "opening_end": None}, examples=[_example(7)], speakers=False
    )
    prompt = runner.calls[0]
    assert "cut 7 " in prompt
    assert "[2] 00:10.0 s2" in prompt
    assert prompt.index("cut 7 ") < prompt.index("[1] 00:00.0 s1")
    runner, *_ = _suggest(_sentences(3), {"passages": [], "opening_end": None})
    assert "[2] 00:10.0 Franck: s2" in runner.calls[0]


def test_no_sentence_asks_nothing():
    runner, events, opinions, missing = _suggest([], {"passages": [], "opening_end": None})
    assert (events, opinions, missing) == ([], [], [])
    assert runner.calls == []
