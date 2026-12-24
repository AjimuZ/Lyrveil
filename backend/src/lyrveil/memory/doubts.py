"""The doubts of a character's memories (ADR 0080): which memories in use contradict each other, so that the user can
settle them together in the Memory Studio. Pure: the persistence layer reads the memories and MemoryStudioService
writes the choice."""

from collections.abc import Sequence
from dataclasses import dataclass

from lyrveil.memory.consistency import SINGLE_VALUED_SUBJECTS, value_hash, values_differ


@dataclass(frozen=True)
class DoubtMemory:
    """A memory in use (active or uncertain) as the doubts see it. `conversation_id` is None for a shared memory."""

    id: str
    conversation_id: str | None
    subject_key: str | None
    value_text: str | None
    durability: str
    status: str
    locked: bool
    needs_review: bool
    conflict_group_id: str | None
    language: str


def contradict(first: DoubtMemory, second: DoubtMemory) -> bool:
    """Tells whether two memories in use of one conversation contradict each other.

    They do when they are in the same conflict group, and when they are lasting, have the same subject and different
    values, and either the subject holds one value at a time or one of them was left uncertain because the other is
    locked. The second rule finds what no group records: guard 4 never writes on a locked memory, and a group can
    lose its members while another memory of the subject comes into use.
    """
    if first.conversation_id is None or first.conversation_id != second.conversation_id:
        return False
    if first.conflict_group_id is not None and first.conflict_group_id == second.conflict_group_id:
        return True
    subject = first.subject_key
    if subject is None or subject != second.subject_key or "temporary" in (first.durability, second.durability):
        return False
    if not values_differ(first.value_text, second.value_text, first.language):
        return False
    return subject in SINGLE_VALUED_SUBJECTS or _held_back(first, second) or _held_back(second, first)


def _held_back(memory: DoubtMemory, other: DoubtMemory) -> bool:
    return memory.status == "uncertain" and memory.needs_review and other.locked


def find_doubts(memories: Sequence[DoubtMemory]) -> list[tuple[DoubtMemory, ...]]:
    """Returns the doubts among `memories`: the sets of memories that contradict each other, directly or through
    another one, with at least one `uncertain` in each.

    Every uncertain memory is in exactly one doubt, and is alone in it when nothing in use contradicts it any more.
    The doubts, and the memories of each, keep the order of `memories`.
    """
    # The number of the doubt each memory is in: two memories that contradict each other bring theirs together.
    numbers = list(range(len(memories)))
    for index, memory in enumerate(memories):
        for other in range(index + 1, len(memories)):
            if numbers[index] != numbers[other] and contradict(memory, memories[other]):
                kept, joined = numbers[index], numbers[other]
                numbers = [kept if number == joined else number for number in numbers]
    doubts: dict[int, list[DoubtMemory]] = {}
    for number, memory in zip(numbers, memories, strict=True):
        doubts.setdefault(number, []).append(memory)
    return [tuple(doubt) for doubt in doubts.values() if any(memory.status == "uncertain" for memory in doubt)]


def subjects_with_two_values(memories: Sequence[DoubtMemory]) -> frozenset[str]:
    """Returns the subjects that two or more of `memories` have with different values, or with a missing one.

    The user who keeps them all says that the subject holds more than one value here, so they cannot keep sharing it:
    guard 3 allows one value of some subjects, and a prompt takes one memory of each.
    """
    values: dict[str, list[str | None]] = {}
    for memory in memories:
        if memory.subject_key is not None:
            values.setdefault(memory.subject_key, []).append(value_hash(memory.value_text, memory.language))
    return frozenset(
        subject for subject, found in values.items() if len(found) > 1 and (None in found or len(set(found)) > 1)
    )
