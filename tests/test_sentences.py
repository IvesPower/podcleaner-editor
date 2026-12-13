from podcleaner_editor.advice.sentences import Sentence, render_numbered, split_sentences
from podcleaner_editor.analysis.words import Word
from podcleaner_editor.timeline import Interval


def test_splits_on_punctuation_and_pauses():
    punct = [Word(" Bonjour.", 0.0, 0.5), Word(" Ça", 0.6, 0.8), Word(" va ?", 0.8, 1.0)]
    out = split_sentences({"julien": punct})
    assert [s.text for s in out] == ["Bonjour.", "Ça va ?"]
    assert (out[1].first_word, out[1].last_word) == (1, 2)
    assert len(split_sentences({"a": [Word(" un", 0.0, 0.5), Word(" deux", 1.3, 1.6)]})) == 2
    assert len(split_sentences({"a": [Word(" un", 0.0, 0.5), Word(" deux", 1.0, 1.3)]})) == 1


def test_long_sentence_is_cut_at_max_s():
    words = [Word(f" w{i}", float(i), i + 1.0) for i in range(40)]
    out = split_sentences({"a": words})
    assert len(out) == 2
    assert all(s.end - s.start <= 30.0 for s in out)


def test_tracks_are_interleaved_and_numbered():
    words = {
        "julien": [Word(" A.", 0.0, 0.5), Word(" C.", 5.0, 5.5)],
        "franck": [Word(" B.", 2.0, 2.5)],
    }
    out = split_sentences(words)
    assert [(s.number, s.track, s.text) for s in out] == [
        (1, "julien", "A."),
        (2, "franck", "B."),
        (3, "julien", "C."),
    ]


def test_render_numbered():
    sentences = [
        Sentence(12, "Julien", 201.4, 205.0, "Salut.", 0, 0),
        Sentence(13, "Franck", 6329.4, 6330.0, "Oui.", 0, 0),
    ]
    assert render_numbered(sentences, speakers=True).splitlines() == [
        "[12] 03:21.4 Julien: Salut.",
        "[13] 105:29.4 Franck: Oui.",
    ]
    assert render_numbered(sentences[:1], speakers=False) == "[12] 03:21.4 Salut."
    out = render_numbered(sentences, speakers=False, film=[Interval(204.0, 210.0)])
    assert out.splitlines()[0] == "[12] 03:21.4 Salut. (film clip playing)"
    assert out.splitlines()[1] == "[13] 105:29.4 Oui."


def test_no_words():
    assert split_sentences({}) == []
    assert split_sentences({"a": []}) == []


def test_pause_at_exact_threshold_splits():
    words = [Word(" un", 0.0, 0.5), Word(" deux", 1.5, 2.0)]
    assert len(split_sentences({"a": words}, pause_s=1.0)) == 2


def test_closing_quotes_and_brackets_end_a_sentence():
    for end in ["fin.»", "fin. »", "fin ?)", 'fin!"', "fin…»", "fin. »"]:
        words = [Word(f" {end}", 0.0, 0.5), Word(" suite", 0.6, 1.0)]
        assert len(split_sentences({"a": words})) == 2, end
