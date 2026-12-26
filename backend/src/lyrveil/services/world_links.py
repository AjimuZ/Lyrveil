"""The worlds that a new conversation or a new scenario starts with (ADR 0118): checked and linked in the transaction
that creates it, so a refused world creates nothing."""

from collections.abc import Sequence

from sqlalchemy import Connection

from lyrveil.domain.errors import ConflictError, NotFoundError
from lyrveil.domain.identifiers import new_id
from lyrveil.domain.lore import BookKind, BookStatus
from lyrveil.persistence import lore as repository

NO_WORLD = "Mondo non trovato."
ONLY_WORLDS = "Il libro di un personaggio non si collega: solo i mondi si collegano."
_ARCHIVED = "Il mondo è archiviato."


def link_worlds(connection: Connection, world_ids: Sequence[str], target: str, target_id: str, now: str) -> None:
    """Links each of `world_ids` to the row `target_id` of `target` (`scenario_id` or `conversation_id`), in the
    caller's transaction. A world named twice, or that the target already has, is linked once.

    Raises NotFoundError for an unknown world, and ConflictError for an archived one, which no reply would read, and
    for the own book of a character."""
    linked = {link.book_id for link in repository.list_target_links(connection, target, target_id)}
    for world_id in dict.fromkeys(world_ids):
        book = repository.get_book(connection, world_id)
        if book is None:
            raise NotFoundError(NO_WORLD)
        if book.kind is not BookKind.WORLD:
            raise ConflictError(ONLY_WORLDS)
        if book.status is BookStatus.ARCHIVED:
            raise ConflictError(_ARCHIVED)
        if world_id not in linked:
            repository.insert_link(connection, new_id(), world_id, target, target_id, now)
