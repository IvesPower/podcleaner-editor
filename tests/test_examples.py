import json

import numpy as np
import pytest

from podcleaner_editor import pipeline
from podcleaner_editor.advice import examples
from podcleaner_editor.advice.examples import (
    CutExample,
    fingerprint,
    load_examples,
    removed_passages,
    save_examples,
)
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.audio_io import ANALYSIS_RATE
from podcleaner_editor.config import Settings
from podcleaner_editor.errors import EditorError
from podcleaner_editor.timeline import Interval


def _words(text: str, step: float = 0.3, start: float = 0.0) -> list[Word]:
    return [
        Word(w, start + i * step, start + i * step + step * 0.8) for i, w in enumerate(text.split())
    ]


def _find(raw, edited):
    return removed_passages(raw, edited, "ep", "fp", "2026-12-13")


def test_removed_passage_becomes_an_example():
    raw = _words("a b c d e f g h")
    edited = _words("a b g h")
    [example] = _find(raw, edited)
    assert example.text == "c d e f"
    assert example.before == "a b"
    assert example.after == "g h"
    assert example.episode == "ep"
    assert example.fingerprint == "fp"
    assert example.added_on == "2026-12-13"
    assert example.duration_s == pytest.approx(raw[5].end - raw[2].start)


def test_before_and_after_are_limited_to_15_words():
    raw = _words(" ".join(f"w{i}" for i in range(60)))
    edited = raw[:30] + raw[33:]
    [example] = _find(raw, edited)
    assert example.before.split() == [f"w{i}" for i in range(15, 30)]
    assert example.after.split() == [f"w{i}" for i in range(33, 48)]


def test_small_differences_are_ignored():
    raw = _words("a b c d e f g h")
    assert _find(raw, _words("a b c X e f g h")) == []
    assert _find(raw, _words("a b c e f g h")) == []
    assert _find(raw, _words("a b c d e f g")) == []  # one word removed alone
    slow = _words("a b c d e f g h", step=0.6)
    [example] = _find(slow, [w for w in slow if w.text not in ("c", "d")])
    assert example.text == "c d"
    assert example.duration_s >= 1.0


def test_a_replace_with_three_more_raw_words_counts():
    raw = _words("a b c d e f g h")
    [example] = _find(raw, _words("a b X g h"))
    assert example.text == "c d e f"


def test_insertions_are_ignored():
    raw = _words("a b c d")
    edited = _words("theme song plays for a while now a b c d")
    assert _find(raw, edited) == []


def test_examples_round_trip_and_replace(tmp_path):
    path = tmp_path / "data" / "cut_examples.jsonl"

    def make(episode, fp, text, day):
        return CutExample(episode, fp, text, "before", "after", 2.0, day)

    first = [make("one", "fp1", "x y z", "2026-12-01"), make("one", "fp1", "p q r", "2026-12-01")]
    second = [make("two", "fp2", "u v w", "2026-12-05")]
    save_examples(path, first)
    save_examples(path, second)
    assert {e.episode for e in load_examples(path)} == {"one", "two"}
    save_examples(path, [make("one", "fp1", "only", "2026-12-10")])
    loaded = load_examples(path)
    assert [e.text for e in loaded] == ["only", "u v w"]  # most recent first
    assert load_examples(path, exclude={"fp1"}) == second
    with path.open("a", encoding="utf-8") as handle:
        handle.write("not json\n")
    assert len(load_examples(path)) == 2
    assert load_examples(tmp_path / "missing.jsonl") == []
    assert not list(path.parent.glob("*.part"))


def test_fingerprint_changes_with_content(tmp_path):
    a = tmp_path / "a.wav"
    a.write_bytes(b"x" * 100)
    first = fingerprint(a)
    assert first.startswith("a.wav:100:")
    assert len(first.split(":")[2]) == 16
    a.write_bytes(b"y" * 100)
    assert fingerprint(a) != first


def test_examples_path_is_in_the_user_data_dir():
    assert examples.examples_path().name == "cut_examples.jsonl"


class _Fake:
    """Words per file stem, `decode` remembering which file is being transcribed."""

    name = "fake"

    def __init__(self, words_by_stem):
        self.words_by_stem = words_by_stem
        self.stem = ""

    def decode(self, path):
        self.stem = path.stem
        return np.zeros(ANALYSIS_RATE * 30, dtype=np.float32)

    def words(self, audio, offset):
        return self.words_by_stem[self.stem]


def _setup(monkeypatch, tmp_path, words_by_stem):
    fake = _Fake(words_by_stem)
    monkeypatch.setattr(pipeline, "decode_mono_16k", fake.decode)
    monkeypatch.setattr(pipeline, "speech_intervals", lambda s, settings: [Interval(0.0, 30.0)])
    monkeypatch.setattr(pipeline, "user_cache_dir", lambda *a, **k: str(tmp_path / "cache"))
    monkeypatch.setattr(examples, "examples_path", lambda: tmp_path / "ex.jsonl")
    for stem in words_by_stem:
        (tmp_path / f"{stem}.wav").write_bytes(stem.encode() * 10)
    return fake


def test_learn_rejects_an_unrelated_edit(monkeypatch, tmp_path):
    fake = _setup(
        monkeypatch,
        tmp_path,
        {"raw": _words("one two three four five six"), "edit": _words("alpha beta gamma delta")},
    )
    with pytest.raises(EditorError, match="only 0% of its words were found"):
        pipeline.learn(
            [tmp_path / "raw.wav"], tmp_path / "edit.wav", "ep", Settings(), transcriber=fake
        )


def test_learn_saves_the_cuts(monkeypatch, tmp_path):
    fake = _setup(
        monkeypatch,
        tmp_path,
        {
            "v1": _words("a b c d e f g h", start=0.0),
            "v2": _words("zz", start=20.0),
            "edit": _words("a b g h", start=0.0) + _words("zz", start=10.0),
        },
    )
    count = pipeline.learn(
        [tmp_path / "v1.wav", tmp_path / "v2.wav"],
        tmp_path / "edit.wav",
        "ep",
        Settings(),
        transcriber=fake,
    )
    assert count == 1
    [saved] = load_examples(tmp_path / "ex.jsonl")
    assert saved.text == "c d e f"
    assert saved.fingerprint == fingerprint(tmp_path / "v1.wav")
    assert saved.added_on == __import__("datetime").date.today().isoformat()
    # a second learn reads the words from the cache
    fake.words_by_stem = {}
    assert (
        pipeline.learn(
            [tmp_path / "v1.wav", tmp_path / "v2.wav"],
            tmp_path / "edit.wav",
            "ep",
            Settings(),
            transcriber=fake,
        )
        == 1
    )


def test_unreadable_or_mistyped_examples_are_skipped(tmp_path):
    good = {
        "episode": "a",
        "fingerprint": "f1",
        "text": "t",
        "before": "b",
        "after": "c",
        "duration_s": 1.5,
        "added_on": "2026-12-01",
    }
    bad_type = {**good, "fingerprint": "f2", "added_on": None}
    bad_bool = {**good, "fingerprint": "f3", "duration_s": True}
    path = tmp_path / "ex.jsonl"
    path.write_text("\n".join(json.dumps(d) for d in (bad_type, good, bad_bool)), "utf-8")
    assert [e.fingerprint for e in load_examples(path)] == ["f1"]
    path.write_bytes(b"\xff\xfe\x00{not utf-8\xc3\x28")
    assert load_examples(path) == []
