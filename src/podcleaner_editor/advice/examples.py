"""Cut examples: what Julien removes by hand, learned by comparing a raw episode with its edit."""

import difflib
import hashlib
import json
import os
from collections.abc import Collection, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from platformdirs import user_data_dir

from podcleaner_editor.analysis.words import Word, normalize

_CONTEXT_WORDS = 15
_MIN_WORDS = 3
_MIN_DURATION_S = 1.0
_FINGERPRINT_BYTES = 1024 * 1024


@dataclass(frozen=True)
class CutExample:
    """A passage removed from an episode, with the words around it."""

    episode: str
    fingerprint: str
    text: str
    before: str
    after: str
    duration_s: float
    added_on: str


def fingerprint(path: Path) -> str:
    """Name, size and a hash of the first MiB: enough to tell one raw recording from another."""
    with path.open("rb") as handle:
        digest = hashlib.sha256(handle.read(_FINGERPRINT_BYTES)).hexdigest()[:16]
    return f"{path.name}:{path.stat().st_size}:{digest}"


def _spoken(words: Sequence[Word]) -> list[Word]:
    return [w for w in words if normalize(w.text)]


def _join(words: Sequence[Word]) -> str:
    return " ".join(w.text.strip() for w in words)


def compare(
    raw: Sequence[Word], edited: Sequence[Word], episode: str, fingerprint: str, added_on: str
) -> tuple[list[CutExample], float]:
    """The removed passages and the share of the edit's words found in the raw (0 to 1)."""
    a, b = _spoken(raw), _spoken(edited)
    blocks = difflib.SequenceMatcher(
        None, [normalize(w.text) for w in a], [normalize(w.text) for w in b], autojunk=False
    ).get_opcodes()
    found = sum(j2 - j1 for tag, _, _, j1, j2 in blocks if tag == "equal")
    found_share = found / len(b) if b else 0.0
    found_cuts = []
    for tag, i1, i2, j1, j2 in blocks:
        removed = a[i1:i2]
        if tag == "delete" or (tag == "replace" and (i2 - i1) - (j2 - j1) >= _MIN_WORDS):
            duration = removed[-1].end - removed[0].start
            if len(removed) >= _MIN_WORDS or duration >= _MIN_DURATION_S:
                found_cuts.append(
                    CutExample(
                        episode,
                        fingerprint,
                        _join(removed),
                        _join(a[max(0, i1 - _CONTEXT_WORDS) : i1]),
                        _join(a[i2 : i2 + _CONTEXT_WORDS]),
                        duration,
                        added_on,
                    )
                )
    return found_cuts, found_share


def removed_passages(
    raw: Sequence[Word], edited: Sequence[Word], episode: str, fingerprint: str, added_on: str
) -> list[CutExample]:
    """The passages of the raw words that the edit no longer has."""
    return compare(raw, edited, episode, fingerprint, added_on)[0]


def examples_path() -> Path:
    return Path(user_data_dir("podcleaner-editor")) / "cut_examples.jsonl"


def _read(path: Path) -> list[CutExample]:
    """The examples in file order; lines that cannot be read are skipped."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return []
    found = []
    for line in lines:
        try:
            example = CutExample(**json.loads(line))
        except (ValueError, TypeError):
            continue
        if _well_typed(example):
            found.append(example)
    return found


def _well_typed(example: CutExample) -> bool:
    """True when every field has the type that the rest of the code relies on."""
    strings = (example.episode, example.fingerprint, example.text)
    strings += (example.before, example.after, example.added_on)
    duration = example.duration_s
    number = isinstance(duration, (int, float)) and not isinstance(duration, bool)
    return number and all(isinstance(value, str) for value in strings)


def load_examples(path: Path, exclude: Collection[str] = ()) -> list[CutExample]:
    """The examples, most recent first, without those of the episodes in `exclude`."""
    kept = [e for e in reversed(_read(path)) if e.fingerprint not in exclude]
    return sorted(kept, key=lambda e: e.added_on, reverse=True)


def save_examples(path: Path, examples: Sequence[CutExample]) -> None:
    """Adds `examples`, replacing those already saved for the same recordings."""
    replaced = {e.fingerprint for e in examples}
    kept = [e for e in _read(path) if e.fingerprint not in replaced]
    text = "".join(json.dumps(asdict(e), ensure_ascii=False) + "\n" for e in [*kept, *examples])
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f".{path.name}.part")
    try:
        part.write_text(text, encoding="utf-8")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)
