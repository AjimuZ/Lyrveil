"""Checks LoreService on a real database (P12.1a): T-LOR-04 (integration half), the stemmed keys of saved entries and
the copy of a world (T-LOR-13)."""

import json
from typing import Any

import pytest
from sqlalchemy import Engine, text

from lyrveil.domain.errors import ConflictError, ContentPolicyBlockedError, NotFoundError, ValidationFailedError
from lyrveil.domain.identifiers import new_id
from lyrveil.domain.lore import BookKind, BookStatus, KeyStems
from lyrveil.jobs.scheduler import read, write
from lyrveil.memory.text import stems
from lyrveil.persistence import lore as repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.lore import LoreService

NOW = "2026-11-27T10:00:00.000Z"
MINOR_TEXT = "Una bambina di sette anni abita al faro."


@pytest.fixture
def service(engine: Engine) -> LoreService:
    upgrade_to_head(engine)
    return LoreService(engine)


def add_character(engine: Engine, first_name: str = "Alba", language: str = "it") -> str:
    character_id = new_id()
    write(
        engine,
        lambda connection: connection.execute(
            text(
                "INSERT INTO characters (id, first_name, age, primary_language, status, created_at, updated_at) "
                "VALUES (:id, :name, 30, :language, 'active', :now, :now)"
            ),
            {"id": character_id, "name": first_name, "language": language, "now": NOW},
        ),
    )
    return character_id


def count(engine: Engine, table: str) -> int:
    return int(read(engine, lambda connection: connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()))


def test_a_world_keeps_its_fields_and_its_defaults(service: LoreService) -> None:
    world = service.create_world({"name": "  Aldara ", "description": "Un regno di mare."})
    assert (world.kind, world.name, world.scan_depth, world.token_budget, world.status) == (
        BookKind.WORLD,
        "Aldara",
        4,
        None,
        BookStatus.ACTIVE,
    )
    assert (world.character_id, world.entry_count, world.source) == (None, 0, {})
    edited = service.update_book(world.id, {"name": "Aldara II", "scan_depth": 20, "token_budget": 900})
    assert (edited.name, edited.scan_depth, edited.token_budget, edited.description) == ("Aldara II", 20, 900, "")
    assert [book.id for book in service.list_worlds()] == [world.id]
    assert service.set_archived(world.id, True).status is BookStatus.ARCHIVED
    assert service.list_worlds() == []
    assert [book.id for book in service.list_worlds(BookStatus.ARCHIVED)] == [world.id]


def test_a_world_that_breaks_a_limit_or_the_content_guard_is_not_stored(service: LoreService, engine: Engine) -> None:
    with pytest.raises(ValidationFailedError):
        service.create_world({"name": "Mondo", "scan_depth": 21})
    with pytest.raises(ValidationFailedError):
        service.create_world({"name": "Mondo", "token_budget": 49})
    with pytest.raises(ContentPolicyBlockedError):
        service.create_world({"name": "Il regno delle bambine"})
    assert count(engine, "lore_books") == 0


def test_a_character_gets_one_own_book_named_after_it(service: LoreService, engine: Engine) -> None:
    character_id = add_character(engine, "Alba")
    book = service.own_book(character_id)
    assert (book.kind, book.character_id, book.name, book.scan_depth) == (BookKind.CHARACTER, character_id, "Alba", 4)
    assert service.own_book(character_id).id == book.id
    assert count(engine, "lore_books") == 1
    with pytest.raises(NotFoundError):
        service.own_book("missing")
    with pytest.raises(ConflictError):
        service.set_archived(book.id, True)
    with pytest.raises(ConflictError):
        service.delete_world(book.id)


def test_an_entry_keeps_its_key_text_and_its_stems(service: LoreService) -> None:
    world = service.create_world({"name": "Aldara"})
    saved = service.create_entry(
        world.id,
        {
            "title": "Il faro",
            "content": "Sorge a nord.",
            "keys": ["Le torri di Aldara", "faro"],
            "exclude_keys": ["Lune"],
        },
    )
    assert saved.keys == ("Le torri di Aldara", "faro")
    assert saved.exclude_keys == ("Lune",)
    assert saved.stems == KeyStems(
        language="it",
        keys=(tuple(stems("Le torri di Aldara", "it")), tuple(stems("faro", "it"))),
        exclude_keys=(tuple(stems("Lune", "it")),),
    )
    assert (saved.enabled, saved.constant, saved.case_sensitive, saved.priority, saved.insertion_order) == (
        True,
        False,
        False,
        0,
        100,
    )
    assert service.get_entry(saved.id) == saved
    assert service.get_book(world.id).entry_count == 1


def test_a_key_with_no_stem_is_refused_and_nothing_is_stored(service: LoreService, engine: Engine) -> None:
    world = service.create_world({"name": "Aldara"})
    with pytest.raises(ValidationFailedError, match="lui"):
        service.create_entry(world.id, {"content": "Un re.", "keys": ["lui"]})
    assert count(engine, "lore_entries") == 0
    kept = service.create_entry(world.id, {"content": "Un re.", "keys": ["re"]})
    with pytest.raises(ValidationFailedError):
        service.update_entry(kept.id, {"content": "Un re.", "keys": ["lui"]})
    assert service.get_entry(kept.id).keys == ("re",)


def test_saving_again_stems_the_keys_again_and_an_own_book_uses_the_characters_language(
    service: LoreService, engine: Engine
) -> None:
    character_id = add_character(engine, "Alba", language="en")
    own = service.own_book(character_id)
    saved = service.create_entry(own.id, {"content": "A tall tower.", "keys": ["towers"]})
    assert saved.stems.language == "en"
    assert saved.stems.keys == (tuple(stems("towers", "en")),)
    changed = service.update_entry(saved.id, {"content": "A tall tower.", "keys": ["lighthouse"]})
    assert changed.stems.keys == (tuple(stems("lighthouse", "en")),)
    assert changed.created_at == saved.created_at


def test_a_title_or_content_that_describes_a_minor_is_refused_and_nothing_is_stored(
    service: LoreService, engine: Engine
) -> None:
    world = service.create_world({"name": "Aldara"})
    with pytest.raises(ContentPolicyBlockedError):
        service.create_entry(world.id, {"content": MINOR_TEXT})
    with pytest.raises(ContentPolicyBlockedError):
        service.create_entry(world.id, {"title": "La bambina del faro", "content": "Un faro."})
    ok = service.create_entry(world.id, {"content": "Un faro."})
    with pytest.raises(ContentPolicyBlockedError):
        service.update_entry(ok.id, {"content": MINOR_TEXT})
    assert service.get_entry(ok.id).content == "Un faro."
    assert count(engine, "lore_entries") == 1


def test_an_entry_over_its_block_maximum_is_stored_and_flagged_as_never_inserted(service: LoreService) -> None:
    world = service.create_world({"name": "Aldara"})
    long_text = "x" * 8000
    over = service.create_entry(world.id, {"content": long_text, "keys": ["faro"]})
    assert over.never_inserted is True
    assert service.get_entry(over.id).content == long_text
    # About 670 estimated tokens: over block 11's maximum of 600, within block 12's maximum of 900.
    middle = {"content": "x" * 2000}
    assert service.create_entry(world.id, {**middle, "constant": True}).never_inserted is True
    assert service.create_entry(world.id, middle).never_inserted is False
    assert service.create_entry(world.id, {"content": "Un faro."}).never_inserted is False


def fill(engine: Engine, book_id: str, contents: list[str]) -> None:
    """Stores one entry for each of `contents`, without the service."""
    columns: dict[str, Any] = {
        "title": "",
        "keys_json": "[]",
        "secondary_keys_json": "[]",
        "exclude_keys_json": "[]",
        "keys_stem_json": "{}",
        "case_sensitive": 0,
        "constant": 0,
        "enabled": 1,
        "priority": 0,
        "insertion_order": 100,
        "note": "",
    }

    def insert(connection: Any) -> None:
        for content in contents:
            repository.insert_entry(connection, new_id(), book_id, {**columns, "content": content}, NOW)

    write(engine, insert)


def test_a_book_holds_at_most_500_entries(service: LoreService, engine: Engine) -> None:
    world = service.create_world({"name": "Aldara"})
    fill(engine, world.id, ["Un faro."] * 499)
    service.create_entry(world.id, {"content": "La cinquecentesima."})
    assert service.get_book(world.id).entry_count == 500
    with pytest.raises(ConflictError, match="500"):
        service.create_entry(world.id, {"content": "Una in più."})
    assert count(engine, "lore_entries") == 500
    other = service.create_world({"name": "Altro"})
    service.create_entry(other.id, {"content": "Un'altra."})


def entry_rows(engine: Engine, book_id: str) -> list[dict[str, Any]]:
    """The stored columns of the entries of a book, in the order of the editor."""
    query = text("SELECT * FROM lore_entries WHERE book_id = :id ORDER BY insertion_order, id")
    return read(engine, lambda connection: [dict(row) for row in connection.execute(query, {"id": book_id}).mappings()])


def test_a_copy_of_a_world_has_its_settings_and_its_entries_as_they_are_stored_and_no_link(
    service: LoreService, engine: Engine
) -> None:
    """T-LOR-13 (ADR 0118): what an import kept is copied too, and a key that today's rules refuse stops nothing."""
    file = {
        "spec": "lorebook_v3",
        "data": {
            "name": "Aldara",
            "description": "Un regno di mare.",
            "scan_depth": 6,
            "token_budget": 300,
            "recursive_scanning": True,
            "extensions": {"mondo": {"colore": "blu"}},
            "entries": [
                {"keys": ["faro"], "content": "Un faro bianco.", "insertion_order": 5, "position": "before_char"},
                {"keys": ["porto"], "content": "Il porto chiude.", "insertion_order": 5, "enabled": False},
                {"keys": [], "content": "Il mare è freddo.", "insertion_order": 1, "constant": True},
            ],
        },
    }
    source, _ = service.import_world(json.dumps(file).encode("utf-8"))
    refused_today = text("UPDATE lore_entries SET keys_json = :keys, note = 'da rivedere' WHERE content = :content")
    values = {"keys": '["lui"]', "content": "Un faro bianco."}
    write(engine, lambda connection: connection.execute(refused_today, values))
    service.add_link(source.id, character_id=add_character(engine))
    source = service.set_archived(source.id, True)

    copy = service.duplicate_world(source.id)
    assert copy.id != source.id
    assert (copy.kind, copy.character_id, copy.name, copy.status) == (
        BookKind.WORLD,
        None,
        "Aldara (copia)",
        BookStatus.ACTIVE,
    )
    assert (copy.description, copy.scan_depth, copy.token_budget) == ("Un regno di mare.", 6, 300)
    assert copy.source == source.source != {}
    assert copy.entry_count == 3

    of_the_row = ("id", "book_id", "created_at", "updated_at")
    stored, copied = entry_rows(engine, source.id), entry_rows(engine, copy.id)
    assert [{name: value for name, value in row.items() if name not in of_the_row} for row in copied] == [
        {name: value for name, value in row.items() if name not in of_the_row} for row in stored
    ]
    assert [row["content"] for row in copied] == ["Il mare è freddo.", "Un faro bianco.", "Il porto chiude."]
    assert {row["id"] for row in copied}.isdisjoint(row["id"] for row in stored)
    assert (service.list_links(copy.id), len(service.list_links(source.id))) == ([], 1)

    # The copy changes alone.
    service.delete_world(source.id)
    assert entry_rows(engine, copy.id) == copied


def test_a_copy_of_a_full_world_with_a_long_name_keeps_the_limits(service: LoreService, engine: Engine) -> None:
    """T-LOR-13."""
    source = service.create_world({"name": "A" * 120})
    contents = [f"Un faro, il numero {number}." for number in range(500)]
    fill(engine, source.id, contents)
    copy = service.duplicate_world(source.id)
    assert (copy.name, copy.entry_count) == ("A" * 112 + " (copia)", 500)
    assert [entry.content for entry in service.list_entries(copy.id)] == contents


def test_the_texts_of_a_copied_world_are_judged_before_its_write_begins_and_a_change_meanwhile_is_judged_too(
    service: LoreService, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T-LOR-13: the guard is slow on a full world, and while a write transaction is open no other write goes on."""
    world = service.create_world({"name": "Aldara"})
    service.create_entry(world.id, {"title": "Il faro", "content": "Un faro bianco.", "constant": True})
    judged: list[tuple[str, str]] = []

    def judge(value: str, label: str) -> None:
        judged.append((label, value))
        if label == "contenuto" and value == "Un faro bianco.":
            # Fails with "database is locked" if the copy already holds the write lock.
            change = text("UPDATE lore_entries SET content = 'Un faro rosso.' WHERE book_id = :id")
            write(engine, lambda connection: connection.execute(change, {"id": world.id}))

    monkeypatch.setattr("lyrveil.services.lore.guard_text", judge)
    copy = service.duplicate_world(world.id)
    assert [entry.content for entry in service.list_entries(copy.id)] == ["Un faro rosso."]
    assert [value for label, value in judged if label == "contenuto"] == ["Un faro bianco.", "Un faro rosso."]


def test_a_world_that_the_content_guard_now_refuses_and_an_own_book_are_not_copied(
    service: LoreService, engine: Engine
) -> None:
    """T-LOR-13: a text that was stored before a rule existed is not copied."""
    names = ("Aldara", "Brume", "Cenere", "Dorsale")
    named, titled, filled, described = (service.create_world({"name": name}) for name in names)
    for world in (titled, filled):
        service.create_entry(world.id, {"title": "Il faro", "content": "Un faro.", "constant": True})

    def store_the_refused_texts(connection: Any) -> None:
        for change, world in (
            ("UPDATE lore_books SET name = :minor WHERE id = :id", named),
            ("UPDATE lore_books SET description = :minor WHERE id = :id", described),
            ("UPDATE lore_entries SET title = :minor WHERE book_id = :id", titled),
            ("UPDATE lore_entries SET content = :minor WHERE book_id = :id", filled),
        ):
            connection.execute(text(change), {"minor": MINOR_TEXT, "id": world.id})

    write(engine, store_the_refused_texts)
    own = service.own_book(add_character(engine))

    for world, label in ((named, "nome"), (described, "descrizione"), (titled, "titolo"), (filled, "contenuto")):
        with pytest.raises(ContentPolicyBlockedError, match=f"«{label}»"):
            service.duplicate_world(world.id)
    with pytest.raises(ConflictError, match="Si duplicano solo i mondi"):
        service.duplicate_world(own.id)
    with pytest.raises(NotFoundError):
        service.duplicate_world(new_id())
    assert (count(engine, "lore_books"), count(engine, "lore_entries")) == (5, 2)


def test_deleting_a_world_deletes_its_entries_and_links_and_a_purged_character_takes_its_book(
    service: LoreService, engine: Engine
) -> None:
    character_id = add_character(engine)
    own = service.own_book(character_id)
    service.create_entry(own.id, {"content": "Una torre."})
    world = service.create_world({"name": "Aldara"})
    entry = service.create_entry(world.id, {"content": "Un faro."})

    def link(connection: Any) -> None:
        connection.execute(
            text("INSERT INTO lore_links (id, book_id, character_id, created_at) VALUES ('l', :book, :c, :now)"),
            {"book": world.id, "c": character_id, "now": NOW},
        )

    write(engine, link)
    assert [item.character_id for item in read(engine, lambda c: repository.list_links(c, world.id))] == [character_id]
    service.delete_world(world.id)
    with pytest.raises(NotFoundError):
        service.get_entry(entry.id)
    assert (count(engine, "lore_links"), count(engine, "lore_books"), count(engine, "lore_entries")) == (0, 1, 1)
    write(engine, lambda c: c.execute(text("DELETE FROM characters WHERE id = :id"), {"id": character_id}))
    assert (count(engine, "lore_books"), count(engine, "lore_entries")) == (0, 0)
