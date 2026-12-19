"""Checking the numbered items of an answer from Claude."""

from collections import Counter
from collections.abc import Collection


def valid_items(
    answer: dict | None, count: int, decisions: Collection[str]
) -> list[tuple[int, str, str]]:
    """The (number, decision, reason) items that are well formed, in answer order.

    A number outside 1..count, a decision outside `decisions` or a reason that is not a
    string voids the item; a number given twice is contradictory, so neither is used.
    """
    if answer is None:
        return []
    items = answer.get("items")
    items = [i for i in items if isinstance(i, dict)] if isinstance(items, list) else []
    counts = Counter(i["number"] for i in items if isinstance(i.get("number"), int))
    valid: list[tuple[int, str, str]] = []
    for item in items:
        number, decision, reason = item.get("number"), item.get("decision"), item.get("reason")
        if (
            not isinstance(number, int)
            or isinstance(number, bool)
            or not 1 <= number <= count
            or counts[number] > 1
            or decision not in decisions
            or not isinstance(reason, str)
        ):
            continue
        valid.append((number, decision, reason))
    return valid
